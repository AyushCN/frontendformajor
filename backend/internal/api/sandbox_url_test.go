package api

import (
	"testing"

	"github.com/api-sandbox-links/backend/internal/config"
	"github.com/api-sandbox-links/backend/internal/db"
)

func TestSandboxURLGeneration(t *testing.T) {
	sb := &db.Sandbox{
		ID:        "74c40f9d-c1cb-40ef-b0b0-00054f88eac8",
		Subdomain: "phh-74c0f",
	}

	tests := []struct {
		name        string
		cfg         *config.Config
		expectedURL string
	}{
		{
			name: "public base url configured without trailing slash",
			cfg: &config.Config{
				SandboxPublicBaseURL: "https://fedora.tail13c0e8.ts.net",
				SandboxBaseDomain:    "127.0.0.1.nip.io",
				GatewayPort:          8090,
			},
			expectedURL: "https://fedora.tail13c0e8.ts.net/sandbox/phh-74c0f/",
		},
		{
			name: "public base url configured with trailing slash",
			cfg: &config.Config{
				SandboxPublicBaseURL: "https://fedora.tail13c0e8.ts.net/",
				SandboxBaseDomain:    "127.0.0.1.nip.io",
				GatewayPort:          8090,
			},
			expectedURL: "https://fedora.tail13c0e8.ts.net/sandbox/phh-74c0f/",
		},
		{
			name: "public base url empty with gateway port 8090",
			cfg: &config.Config{
				SandboxBaseDomain: "127.0.0.1.nip.io",
				GatewayPort:       8090,
			},
			expectedURL: "http://phh-74c0f.127.0.0.1.nip.io:8090",
		},
		{
			name: "public base url empty with standard port 80",
			cfg: &config.Config{
				SandboxBaseDomain: "127.0.0.1.nip.io",
				GatewayPort:       80,
			},
			expectedURL: "http://phh-74c0f.127.0.0.1.nip.io",
		},
		{
			name: "public base url empty with standard port 443",
			cfg: &config.Config{
				SandboxBaseDomain: "127.0.0.1.nip.io",
				GatewayPort:       443,
			},
			expectedURL: "http://phh-74c0f.127.0.0.1.nip.io",
		},
		{
			name:        "config is nil",
			cfg:         nil,
			expectedURL: "http://phh-74c0f.sandbox.localhost",
		},
	}

	for _, tc := range tests {
		t.Run(tc.name, func(t *testing.T) {
			s := &Server{
				cfg: tc.cfg,
			}
			json := s.sandboxJSONWithProject(sb, "test-project-id")
			gotURL, ok := json["url"].(string)
			if !ok {
				t.Fatalf("expected string url in sandbox json, got %T", json["url"])
			}
			if gotURL != tc.expectedURL {
				t.Errorf("url = %q, want %q", gotURL, tc.expectedURL)
			}
		})
	}
}
