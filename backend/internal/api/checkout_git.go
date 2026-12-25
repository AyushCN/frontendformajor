package api

import (
	"errors"
	"io"
	"net/http"
	"os"
	"path/filepath"
	"slices"
	"strings"
	"time"

	"github.com/api-sandbox-links/backend/internal/db"
	gogit "github.com/go-git/go-git/v5"
)

// Use only a local Git directory in the authorized checkout. In particular,
// never follow a worktree .git pointer or search parent repositories.
func (s *Server) gitCheckout(sb *db.Sandbox) (string, error) {
	if sb.DestroyedAt != nil || sb.Status == db.StatusExpired || sb.Status == db.StatusDeleted {
		return "", os.ErrInvalid
	}
	root, err := existingCheckout(s.cfg.SandboxWorkDir, sb.Subdomain)
	if err != nil {
		return "", err
	}
	defer root.Close()
	meta, err := root.Lstat(".git")
	if err != nil || !meta.IsDir() {
		return "", os.ErrInvalid
	}
	return filepath.Join(s.cfg.SandboxWorkDir, sb.Subdomain), nil
}

func (s *Server) handleGitMetadata(operation string) http.HandlerFunc {
	return func(w http.ResponseWriter, r *http.Request) {
		sb, ok := s.requireSandboxRole(w, r, db.ProjectMemberRoleViewer)
		if !ok {
			return
		}
		lock, err := s.locks().AcquireCommit(r.Context(), sb.ID)
		if err != nil {
			writeErr(w, 409, "checkout busy")
			return
		}
		defer lock.Release()
		dir, err := s.gitCheckout(sb)
		if err != nil {
			writeErr(w, 404, "checkout unavailable")
			return
		}
		repo, err := gogit.PlainOpen(dir)
		if err != nil {
			writeErr(w, 409, "repository unavailable")
			return
		}
		head, err := repo.Head()
		if err != nil {
			writeErr(w, 409, "no repository head")
			return
		}
		switch operation {
		case "log":
			boundaries, err := repo.Storer.Shallow()
			if err != nil {
				break
			}
			it, err := repo.Log(&gogit.LogOptions{From: head.Hash()})
			if err != nil {
				break
			}
			defer it.Close()
			commits := []map[string]string{}
			shallow := false
			for len(commits) < 10 {
				c, err := it.Next()
				if errors.Is(err, io.EOF) {
					break
				}
				if err != nil {
					writeErr(w, 409, "cannot read history")
					return
				}
				hash := c.Hash.String()
				commits = append(commits, map[string]string{"hash": hash, "shortHash": hash[:7], "message": strings.SplitN(c.Message, "\n", 2)[0], "author": c.Author.Name, "date": c.Committer.When.Format(time.RFC3339)})
				// go-git follows parents beyond the clone's recorded boundary.
				if slices.Contains(boundaries, c.Hash) {
					shallow = true
					break
				}
			}
			writeJSON(w, 200, map[string]any{"commits": commits, "shallow": shallow})
			return
		}
		writeErr(w, 409, "cannot read Git metadata")
	}
}
