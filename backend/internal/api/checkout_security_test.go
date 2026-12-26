//go:build linux

package api

import (
	"fmt"
	"net/http"
	"net/http/httptest"

	"os"
	"os/exec"
	"path/filepath"
	"strings"
	"testing"
	"time"

	"github.com/api-sandbox-links/backend/internal/config"
	"github.com/api-sandbox-links/backend/internal/db"

	"github.com/api-sandbox-links/backend/internal/secret"
)

func TestShallowCommitHistory(t *testing.T) {
	root := t.TempDir()
	m := newUnifiedMockStore()
	for i, id := range []string{"owner", "viewer", "other"} {
		m.users[id] = &db.User{ID: id, GithubID: int64(i + 1)}
	}
	for _, id := range []string{"owner", "other"} {
		m.repositories[id] = &db.Repository{ID: id, UserID: id}
		m.sandboxes[id] = &db.Sandbox{ID: id, RepositoryID: id, Subdomain: id, Status: db.StatusRunning, ContainerID: "previous"}
		if err := os.Mkdir(filepath.Join(root, id), 0700); err != nil {
			t.Fatal(err)
		}
		if err := os.WriteFile(filepath.Join(root, id, "data"), []byte(id+"-only"), 0600); err != nil {
			t.Fatal(err)
		}
	}
	m.projectSandboxes["owner"] = "shared"
	m.members["shared"] = map[string]*db.ProjectMember{"owner": {Role: db.ProjectMemberRoleOwner}, "viewer": {Role: db.ProjectMemberRoleViewer}}
	box, _ := secret.NewBox(validTestEncryptionKey())

	s := New(&config.Config{SandboxWorkDir: root, EncryptionKey: validTestEncryptionKey()}, m, nil, nil, nil, box, nil, nil)
	h := s.Router()
	request := func(user, method, path, body string, code int) string {
		t.Helper()
		req := httptest.NewRequest(method, "/api/sandboxes/"+path, strings.NewReader(body))
		req.Header.Set("Content-Type", "application/json")
		if user != "" {
			enc, err := box.Encrypt([]byte(fmt.Sprintf("%d:%d:nonce", m.users[user].GithubID, time.Now().Unix())))
			if err != nil {
				t.Fatal(err)
			}
			req.AddCookie(&http.Cookie{Name: oauthStateCookie, Value: string(enc)})
		}
		w := httptest.NewRecorder()
		h.ServeHTTP(w, req)
		if (code > 0 && w.Code != code) || (code == 0 && (w.Code < 400 || w.Code >= 500)) {
			t.Fatalf("%s %s %s got %d %s", user, method, path, w.Code, w.Body)
		}
		return w.Body.String()
	}
	// Exercise the same viewer route against a real depth-one checkout.
	func() {
		source := t.TempDir()
		run := func(dir string, args ...string) {
			t.Helper()
			cmd := exec.Command("git", append([]string{"-c", "user.name=Test", "-c", "user.email=test@example.org", "-c", "commit.gpgsign=false"}, args...)...)
			cmd.Dir = dir
			if out, err := cmd.CombinedOutput(); err != nil {
				t.Fatalf("%v: %s", err, out)
			}
		}
		run(source, "init")
		run(source, "commit", "--allow-empty", "-m", "older")
		run(source, "commit", "--allow-empty", "-m", "shallow tip")
		run(root, "clone", "--depth=1", "file://"+source, "history")
		m.sandboxes["owner"].Subdomain = "history"
		defer func() { m.sandboxes["owner"].Subdomain = "owner" }()
		run(filepath.Join(root, "history"), "commit", "--allow-empty", "-m", "local edit")
		body := request("viewer", "GET", "owner/git/log", "", 200)
		if !strings.Contains(body, "local edit") || !strings.Contains(body, "shallow tip") || strings.Contains(body, "older") || !strings.Contains(body, `"shallow":true`) {
			t.Fatal(body)
		}
	}()
}
