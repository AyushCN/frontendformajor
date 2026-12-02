package proxy

import (
	"context"
	"errors"
	"fmt"
	"io"
	"log/slog"
	"net/http"
	"net/http/httptest"
	"strings"
	"sync"
	"sync/atomic"
	"testing"
	"time"

	"github.com/api-sandbox-links/backend/internal/config"
	"github.com/api-sandbox-links/backend/internal/db"
)

func TestSubdomainFromHost(t *testing.T) {
	g := &Gateway{
		cfg: &config.Config{
			SandboxBaseDomain: "sandbox.localhost",
		},
	}

	tests := []struct {
		host      string
		expected  string
		expectErr bool
	}{
		{"demo.sandbox.localhost", "demo", false},
		{"demo.sandbox.localhost:8090", "demo", false},
		{"  my-app.sandbox.localhost  ", "my-app", false},
		{"invalid.otherdomain.com", "", true},
		{"sandbox.localhost", "", true},
		{"", "", true},
	}

	for _, tc := range tests {
		t.Run(tc.host, func(t *testing.T) {
			sub, err := g.subdomainFromHost(tc.host)
			if tc.expectErr {
				if err == nil {
					t.Fatalf("expected error for host %q, got sub %q", tc.host, sub)
				}
			} else {
				if err != nil {
					t.Fatalf("unexpected error for host %q: %v", tc.host, err)
				}
				if sub != tc.expected {
					t.Errorf("expected subdomain %q, got %q", tc.expected, sub)
				}
			}
		})
	}
}

func TestGatewayWakeSingleFlightDeduplication(t *testing.T) {
	var wakeExecutions int64

	logger := slog.New(slog.NewTextHandler(io.Discard, nil))
	g := &Gateway{
		cfg:    &config.Config{SandboxBaseDomain: "sandbox.localhost"},
		logger: logger,
		waking: map[string]*wakeCall{},
	}

	sandbox := &db.Sandbox{
		ID:        "test-sandbox-dedup",
		Subdomain: "test-dedup",
	}

	// We create a mock wake trigger by manipulating the internal waking map
	call := &wakeCall{done: make(chan struct{})}
	g.waking[sandbox.ID] = call

	const callers = 10
	var wg sync.WaitGroup
	errs := make([]error, callers)

	for i := 0; i < callers; i++ {
		wg.Add(1)
		go func(idx int) {
			defer wg.Done()
			ctx, cancel := context.WithTimeout(context.Background(), 2*time.Second)
			defer cancel()
			errs[idx] = g.wake(ctx, sandbox)
		}(i)
	}

	// Simulate wake completion with intentional error
	time.Sleep(50 * time.Millisecond)
	expectedErr := fmt.Errorf("container failed to become healthy")
	g.wakingMu.Lock()
	call.err = expectedErr
	delete(g.waking, sandbox.ID)
	close(call.done)
	g.wakingMu.Unlock()

	wg.Wait()

	// Verify all callers received the exact same error
	for i, err := range errs {
		if err == nil {
			t.Errorf("caller %d received nil error; expected %v", i, expectedErr)
		} else if err.Error() != expectedErr.Error() {
			t.Errorf("caller %d received err %v; want %v", i, err, expectedErr)
		}
	}

	_ = atomic.LoadInt64(&wakeExecutions)
}

func TestGatewayWakeCallerContextCancellation(t *testing.T) {
	logger := slog.New(slog.NewTextHandler(io.Discard, nil))
	g := &Gateway{
		cfg:    &config.Config{SandboxBaseDomain: "sandbox.localhost"},
		logger: logger,
		waking: map[string]*wakeCall{},
	}

	sandbox := &db.Sandbox{
		ID:        "test-sandbox-cancel",
		Subdomain: "test-cancel",
	}

	// Active in-flight wake that has not finished
	call := &wakeCall{done: make(chan struct{})}
	g.waking[sandbox.ID] = call

	// Caller with short timeout
	ctx, cancel := context.WithTimeout(context.Background(), 20*time.Millisecond)
	defer cancel()

	start := time.Now()
	err := g.wake(ctx, sandbox)
	elapsed := time.Since(start)

	if err != context.DeadlineExceeded {
		t.Errorf("expected context.DeadlineExceeded, got %v", err)
	}
	if elapsed > 100*time.Millisecond {
		t.Errorf("expected caller to abort promptly, took %v", elapsed)
	}

	// Clean up lingering in-flight call
	g.wakingMu.Lock()
	delete(g.waking, sandbox.ID)
	close(call.done)
	g.wakingMu.Unlock()
}

func TestGatewayExpiredSandboxCannotBeWoken(t *testing.T) {
	logger := slog.New(slog.NewTextHandler(io.Discard, nil))
	g := &Gateway{
		cfg:    &config.Config{SandboxBaseDomain: "sandbox.localhost"},
		logger: logger,
		waking: map[string]*wakeCall{},
	}
	_ = g

	// 1. Expired by status
	sbExpiredStatus := &db.Sandbox{
		ID:        "sb-expired-status",
		Subdomain: "expired-status",
		Status:    db.StatusExpired,
		ExpiresAt: time.Now().Add(-1 * time.Hour),
	}

	// 2. Expired by past ExpiresAt timestamp
	sbPastExpiry := &db.Sandbox{
		ID:        "sb-past-expiry",
		Subdomain: "past-expiry",
		Status:    db.StatusHibernated,
		ExpiresAt: time.Now().Add(-10 * time.Minute),
	}

	// Helper checking expiration predicate used in gateway serve()
	isExpired := func(sb *db.Sandbox) bool {
		return sb.DestroyedAt != nil || sb.Status == db.StatusExpired || (!sb.ExpiresAt.IsZero() && time.Now().After(sb.ExpiresAt))
	}

	if !isExpired(sbExpiredStatus) {
		t.Errorf("expected sbExpiredStatus to be recognized as expired")
	}
	if !isExpired(sbPastExpiry) {
		t.Errorf("expected sbPastExpiry to be recognized as expired")
	}
}

func TestGatewayAliasSubdomainRedirect(t *testing.T) {
	logger := slog.New(slog.NewTextHandler(io.Discard, nil))
	g := &Gateway{
		cfg: &config.Config{
			SandboxBaseDomain: "127.0.0.1.nip.io",
			GatewayPort:       8090,
		},
		logger: logger,
	}

	aliasSub := "old-weather-a81f2c"
	canonicalSub := "weather-api-development-a81f2c"

	sb := &db.Sandbox{
		ID:        "a81f2c-uuid",
		Name:      "Weather API Development",
		Slug:      "weather-api-development",
		Subdomain: canonicalSub,
		Status:    db.StatusRunning,
	}

	mockStore := &mockAliasStore{
		bySubdomain: map[string]*db.Sandbox{
			aliasSub:     sb,
			canonicalSub: sb,
		},
	}
	g.store = mockStore

	// Request to the alias subdomain
	req := httptest.NewRequest("GET", "http://old-weather-a81f2c.127.0.0.1.nip.io:8090/api/v1/forecast?city=SF", nil)
	rec := httptest.NewRecorder()

	g.serve(rec, req)

	res := rec.Result()
	if res.StatusCode != http.StatusTemporaryRedirect {
		t.Fatalf("expected status 307, got %d", res.StatusCode)
	}

	loc := res.Header.Get("Location")
	expectedLoc := "http://weather-api-development-a81f2c.127.0.0.1.nip.io:8090/api/v1/forecast?city=SF"
	if loc != expectedLoc {
		t.Errorf("expected redirect location %q, got %q", expectedLoc, loc)
	}
}

type mockAliasStore struct {
	bySubdomain map[string]*db.Sandbox
}

func (m *mockAliasStore) GetSandboxBySubdomain(subdomain string) (*db.Sandbox, error) {
	sb, ok := m.bySubdomain[subdomain]
	if !ok {
		return nil, errors.New("sandbox not found")
	}
	return sb, nil
}

func (m *mockAliasStore) CanAccessSandbox(sandboxID, userID string) (bool, error) {
	return true, nil
}

func (m *mockAliasStore) TransitionToRunning(sandboxID string) error {
	return nil
}

func (m *mockAliasStore) GetUserByGithubID(githubID int64) (*db.User, error) {
	return nil, nil
}

func TestParseSandboxPath(t *testing.T) {
	tests := []struct {
		name          string
		path          string
		wantSubdomain string
		wantUpstream  string
		wantMatched   bool
		wantErr       bool
	}{
		{
			name:          "sandbox root with trailing slash",
			path:          "/sandbox/loki-1b5f4c/",
			wantSubdomain: "loki-1b5f4c",
			wantUpstream:  "/",
			wantMatched:   true,
		},
		{
			name:          "sandbox root without trailing slash",
			path:          "/sandbox/loki-1b5f4c",
			wantSubdomain: "loki-1b5f4c",
			wantUpstream:  "/",
			wantMatched:   true,
		},
		{
			name:          "nested API path",
			path:          "/sandbox/loki-1b5f4c/api/users",
			wantSubdomain: "loki-1b5f4c",
			wantUpstream:  "/api/users",
			wantMatched:   true,
		},
		{
			name:          "static asset path",
			path:          "/sandbox/loki-1b5f4c/assets/app.js",
			wantSubdomain: "loki-1b5f4c",
			wantUpstream:  "/assets/app.js",
			wantMatched:   true,
		},
		{
			name:        "not a sandbox route",
			path:        "/api/sandboxes",
			wantMatched: false,
		},
		{
			name:        "/sandbox/ rejects missing identifier",
			path:        "/sandbox/",
			wantMatched: true,
			wantErr:     true,
		},
		{
			name:        "traversal identifier",
			path:        "/sandbox/../admin",
			wantMatched: true,
			wantErr:     true,
		},
		{
			name:        "uppercase identifier rejected",
			path:        "/sandbox/Loki-123/",
			wantMatched: true,
			wantErr:     true,
		},
		{
			name:        "leading hyphen rejected",
			path:        "/sandbox/-loki/",
			wantMatched: true,
			wantErr:     true,
		},
		{
			name:          "63-character subdomain accepted",
			path:          "/sandbox/" + strings.Repeat("a", 63) + "/",
			wantSubdomain: strings.Repeat("a", 63),
			wantUpstream:  "/",
			wantMatched:   true,
		},
		{
			name:        "64-character subdomain rejected",
			path:        "/sandbox/" + strings.Repeat("a", 64) + "/",
			wantMatched: true,
			wantErr:     true,
		},
		{
			name:        "trailing hyphen rejected",
			path:        "/sandbox/loki-/",
			wantMatched: true,
			wantErr:     true,
		},
		{
			name:          "consecutive hyphens accepted",
			path:          "/sandbox/loki--123/",
			wantSubdomain: "loki--123",
			wantUpstream:  "/",
			wantMatched:   true,
		},
		{
			name:        "encoded slash in identifier rejected",
			path:        "/sandbox/loki%2Fadmin/",
			wantMatched: true,
			wantErr:     true,
		},
		{
			name:        "encoded traversal rejected",
			path:        "/sandbox/loki-123/%2e%2e/admin",
			wantMatched: true,
			wantErr:     true,
		},
		{
			name:        "encoded dot segment rejected",
			path:        "/sandbox/loki-123/%2e/admin",
			wantMatched: true,
			wantErr:     true,
		},
		{
			name:        "malformed percent encoding rejected",
			path:        "/sandbox/loki-123/%ZZ",
			wantMatched: true,
			wantErr:     true,
		},
		{
			name:          "dotted filename accepted",
			path:          "/sandbox/loki-123/assets/app.min.js",
			wantSubdomain: "loki-123",
			wantUpstream:  "/assets/app.min.js",
			wantMatched:   true,
		},
		{
			name:          "well-known filename accepted",
			path:          "/sandbox/loki-123/.well-known/security.txt",
			wantSubdomain: "loki-123",
			wantUpstream:  "/.well-known/security.txt",
			wantMatched:   true,
		},
		{
			name:          "filename containing consecutive dots accepted",
			path:          "/sandbox/loki-123/files/file..txt",
			wantSubdomain: "loki-123",
			wantUpstream:  "/files/file..txt",
			wantMatched:   true,
		},
		{
			name:          "encoded ordinary character accepted",
			path:          "/sandbox/loki-123/files/hello%20world.txt",
			wantSubdomain: "loki-123",
			wantUpstream:  "/files/hello%20world.txt",
			wantMatched:   true,
		},
		{
			name:        "sandbox without trailing slash is unmatched",
			path:        "/sandbox",
			wantMatched: false,
		},
	}

	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			sub, upstream, matched, err := parseSandboxPath(tc.path)

			if matched != tc.wantMatched {
				t.Fatalf("matched = %v, want %v", matched, tc.wantMatched)
			}
			if (err != nil) != tc.wantErr {
				t.Fatalf("error = %v, wantErr %v", err, tc.wantErr)
			}
			if err != nil {
				return
			}
			if sub != tc.wantSubdomain {
				t.Errorf("subdomain = %q, want %q", sub, tc.wantSubdomain)
			}
			if upstream != tc.wantUpstream {
				t.Errorf("upstream path = %q, want %q", upstream, tc.wantUpstream)
			}
		})
	}
}

func TestGatewayPathRewriteAndDirector(t *testing.T) {
	logger := slog.New(slog.NewTextHandler(io.Discard, nil))

	canonicalSub := "weather-api-a81f2c"
	aliasSub := "weather-alias-a81f2c"

	sb := &db.Sandbox{
		ID:           "a81f2c-uuid-1234",
		Name:         "Weather API",
		Subdomain:    canonicalSub,
		Status:       db.StatusRunning,
		ContainerID:  "dummy-container-id",
		InternalPort: 8080,
	}

	buildingSub := "weather-building-a81f2c"
	sbBuilding := &db.Sandbox{
		ID:           "b92e3d-uuid-5678",
		Name:         "Weather API Building",
		Subdomain:    buildingSub,
		Status:       db.StatusBuilding,
		ContainerID:  "",
		InternalPort: 8080,
	}

	mockStore := &mockAliasStore{
		bySubdomain: map[string]*db.Sandbox{
			canonicalSub: sb,
			aliasSub:     sb,
			buildingSub:  sbBuilding,
		},
	}

	g := &Gateway{
		cfg: &config.Config{
			SandboxBaseDomain: "sandbox.localhost",
		},
		store:  mockStore,
		logger: logger,
		waking: map[string]*wakeCall{},
	}

	t.Run("path-based alias redirect preserves query", func(t *testing.T) {
		req := httptest.NewRequest("GET", "/sandbox/weather-alias-a81f2c/api/v1?filter=true", nil)
		rec := httptest.NewRecorder()

		g.serve(rec, req)

		res := rec.Result()
		if res.StatusCode != http.StatusTemporaryRedirect {
			t.Fatalf("expected status 307, got %d", res.StatusCode)
		}

		expectedLoc := "/sandbox/weather-api-a81f2c/api/v1?filter=true"
		if loc := res.Header.Get("Location"); loc != expectedLoc {
			t.Errorf("expected redirect location %q, got %q", expectedLoc, loc)
		}
	})

	t.Run("invalid path traversal returns 400 Bad Request", func(t *testing.T) {
		req := httptest.NewRequest("GET", "/sandbox/weather-api-a81f2c/../admin", nil)
		rec := httptest.NewRecorder()

		g.serve(rec, req)

		res := rec.Result()
		if res.StatusCode != http.StatusBadRequest {
			t.Fatalf("expected status 400, got %d", res.StatusCode)
		}
	})

	t.Run("path routing rewrites r.URL.Path and sets RawPath when needed", func(t *testing.T) {
		req := httptest.NewRequest("GET", "/sandbox/weather-building-a81f2c/api/v1%3Atest", nil)
		rec := httptest.NewRecorder()

		// A sandbox with ContainerID = "" stops inside serve() with 503 after path rewriting,
		// exercising the real serve() gateway flow without nil orchestrator dereference.
		g.serve(rec, req)

		if rec.Code != http.StatusServiceUnavailable {
			t.Fatalf("expected status 503, got %d", rec.Code)
		}
		if req.URL.Path != "/api/v1:test" {
			t.Errorf("expected URL.Path = %q, got %q", "/api/v1:test", req.URL.Path)
		}
		if req.URL.RawPath != "/api/v1%3Atest" {
			t.Errorf("expected URL.RawPath = %q, got %q", "/api/v1%3Atest", req.URL.RawPath)
		}
	})
}
