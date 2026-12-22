// Package web contains the browser-side state store and HTML renderer.
package web

import (
	"bytes"
	"encoding/json"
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

	locksMu sync.Mutex
	locks   map[int]*sync.Mutex
}

func NewStore(baseURL string, client *http.Client) *Store {
	if client == nil {
		client = http.DefaultClient
	}
	return &Store{
		baseURL: strings.TrimRight(baseURL, "/"),
		client:  client,
		tasks:   []model.Task{},
		locks:   make(map[int]*sync.Mutex),
	}
}

func (s *Store) taskLock(id int) *sync.Mutex {
	s.locksMu.Lock()
	defer s.locksMu.Unlock()
	m, ok := s.locks[id]
	if !ok {
		m = &sync.Mutex{}
		s.locks[id] = m
	}
	return m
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

// Toggle optimistically flips done and rolls back if the PATCH fails. It shares
// the per-task ordering lock with Edit.
func (s *Store) Toggle(id int) error {
	lock := s.taskLock(id)
	lock.Lock()
	defer lock.Unlock()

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

	payload, _ := json.Marshal(map[string]any{"done": nextDone})
	return s.sendPatch(id, before, payload)
}

// Edit optimistically applies title/notes/done, sends PATCH /api/tasks/{id},
// merges the server task or rolls back, and serializes mutations per task.
func (s *Store) Edit(id int, patch model.TaskPatch) error {
	lock := s.taskLock(id)
	lock.Lock()
	defer lock.Unlock()

	s.mu.Lock()
	idx := s.indexLocked(id)
	if idx == -1 {
		s.mu.Unlock()
		s.setError(fmt.Sprintf("task %d not found", id))
		return fmt.Errorf("task %d not found", id)
	}
	before := s.tasks[idx]
	next := before
	if patch.Title != nil {
		next.Title = strings.TrimSpace(*patch.Title)
	}
	if patch.Notes != nil {
		next.Notes = *patch.Notes
	}
	if patch.Done != nil {
		next.Done = *patch.Done
	}
	s.tasks[idx] = next
	s.mu.Unlock()

	payload, err := json.Marshal(patch)
	if err != nil {
		s.rollback(id, before, "failed to encode update")
		return err
	}
	return s.sendPatch(id, before, payload)
}

// sendPatch sends the already-applied optimistic state; caller holds the task
// lock.
func (s *Store) sendPatch(id int, before model.Task, payload []byte) error {
	req, err := http.NewRequest(http.MethodPatch, fmt.Sprintf("%s/api/tasks/%d", s.baseURL, id), bytes.NewReader(payload))
	if err != nil {
		s.rollback(id, before, "failed to build update")
		return err
	}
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
