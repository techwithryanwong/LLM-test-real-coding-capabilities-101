// Package web contains the browser-side state store and HTML renderer.
package web

import (
	"bytes"
	"encoding/json"
	"errors"
	"fmt"
	"io"
	"net/http"
	"strings"
	"sync"

	"bench/task05/model"
)

// Store is the frontend state container. It talks to the backend over HTTP and
// keeps the local task list plus a last-error message for the UI.
type Store struct {
	baseURL string
	client  *http.Client

	mu     sync.RWMutex
	tasks  []model.Task
	errMsg string
}

func NewStore(baseURL string, client *http.Client) *Store {
	if client == nil {
		client = http.DefaultClient
	}
	return &Store{
		baseURL: strings.TrimRight(baseURL, "/"),
		client:  client,
		tasks:   []model.Task{},
	}
}

func (s *Store) Load() error {
	resp, err := s.client.Get(s.baseURL + "/api/tasks")
	if err != nil {
		s.setError("failed to load tasks")
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		s.setError("failed to load tasks")
		return fmt.Errorf("load tasks: status %d", resp.StatusCode)
	}
	var tasks []model.Task
	if err := json.NewDecoder(resp.Body).Decode(&tasks); err != nil {
		s.setError("failed to decode tasks")
		return err
	}
	if tasks == nil {
		tasks = []model.Task{}
	}
	s.mu.Lock()
	s.tasks = cloneTasks(tasks)
	s.errMsg = ""
	s.mu.Unlock()
	return nil
}

func (s *Store) Tasks() []model.Task {
	s.mu.RLock()
	defer s.mu.RUnlock()
	return cloneTasks(s.tasks)
}

func (s *Store) Error() string {
	s.mu.RLock()
	defer s.mu.RUnlock()
	return s.errMsg
}

func (s *Store) setError(msg string) {
	s.mu.Lock()
	s.errMsg = msg
	s.mu.Unlock()
}

// Toggle optimistically flips done and rolls back if the PATCH fails.
func (s *Store) Toggle(id int) error {
	s.mu.Lock()
	idx := s.indexLocked(id)
	if idx == -1 {
		s.mu.Unlock()
		return fmt.Errorf("task %d not found", id)
	}
	before := s.tasks[idx]
	nextDone := !before.Done
	s.tasks[idx].Done = nextDone
	s.mu.Unlock()

	body, _ := json.Marshal(map[string]any{"done": nextDone})
	req, _ := http.NewRequest(http.MethodPatch, fmt.Sprintf("%s/api/tasks/%d", s.baseURL, id), bytes.NewReader(body))
	req.Header.Set("Content-Type", "application/json")
	resp, err := s.client.Do(req)
	if err != nil {
		s.rollback(id, before, "failed to update task")
		return err
	}
	defer resp.Body.Close()
	if resp.StatusCode < 200 || resp.StatusCode >= 300 {
		_, _ = io.Copy(io.Discard, resp.Body)
		s.rollback(id, before, fmt.Sprintf("update failed (HTTP %d)", resp.StatusCode))
		return fmt.Errorf("patch task %d: status %d", id, resp.StatusCode)
	}
	var updated model.Task
	if err := json.NewDecoder(resp.Body).Decode(&updated); err != nil {
		s.rollback(id, before, "invalid server response")
		return err
	}
	s.mu.Lock()
	if i := s.indexLocked(id); i != -1 {
		s.tasks[i] = updated
	}
	s.errMsg = ""
	s.mu.Unlock()
	return nil
}

// Edit is the new feature stub. A correct implementation performs an optimistic
// update, sends PATCH /api/tasks/{id}, merges the server task or rolls back,
// and orders mutations for the same task.
func (s *Store) Edit(id int, patch model.TaskPatch) error {
	_ = patch
	_ = id
	s.setError("edit is not implemented yet")
	return errors.New("edit is not implemented yet")
}

func (s *Store) rollback(id int, before model.Task, msg string) {
	s.mu.Lock()
	if i := s.indexLocked(id); i != -1 {
		s.tasks[i] = before
	}
	s.errMsg = msg
	s.mu.Unlock()
}

func (s *Store) indexLocked(id int) int {
	for i := range s.tasks {
		if s.tasks[i].ID == id {
			return i
		}
	}
	return -1
}

func cloneTasks(in []model.Task) []model.Task {
	out := make([]model.Task, len(in))
	copy(out, in)
	return out
}
