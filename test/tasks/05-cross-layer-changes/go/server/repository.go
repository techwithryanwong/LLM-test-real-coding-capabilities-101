// Package server implements the task HTTP API and file-backed persistence.
package server

import (
	"encoding/json"
	"errors"
	"net/http"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"

	"bench/task05/model"
)

type persistedState struct {
	NextID int          `json:"nextId"`
	Tasks  []model.Task `json:"tasks"`
}

// Repository owns tasks and persists them to dataFile. An empty dataFile keeps
// state in memory only.
type Repository struct {
	mu       sync.Mutex
	dataFile string
	nextID   int
	tasks    []model.Task
}

func NewRepository(dataFile string) (*Repository, error) {
	r := &Repository{dataFile: dataFile, nextID: 1, tasks: []model.Task{}}
	if dataFile == "" {
		return r, nil
	}
	data, err := os.ReadFile(dataFile)
	if errors.Is(err, os.ErrNotExist) {
		return r, nil
	}
	if err != nil {
		return nil, err
	}
	if len(strings.TrimSpace(string(data))) == 0 {
		return r, nil
	}
	var st persistedState
	if err := json.Unmarshal(data, &st); err != nil {
		return nil, err
	}
	if st.Tasks != nil {
		r.tasks = st.Tasks
	}
	r.nextID = st.NextID
	maxID := 0
	for _, t := range r.tasks {
		if t.ID > maxID {
			maxID = t.ID
		}
	}
	if r.nextID <= maxID {
		r.nextID = maxID + 1
	}
	if r.nextID < 1 {
		r.nextID = 1
	}
	return r, nil
}

// Starter persistence: non-atomic write of the legacy fields. Notes and version
// happen to be in the struct but the handler never updates them yet.
func (r *Repository) saveLocked() error {
	if r.dataFile == "" {
		return nil
	}
	if dir := filepath.Dir(r.dataFile); dir != "." {
		if err := os.MkdirAll(dir, 0o755); err != nil {
			return err
		}
	}
	data, err := json.MarshalIndent(persistedState{NextID: r.nextID, Tasks: r.tasks}, "", "  ")
	if err != nil {
		return err
	}
	return os.WriteFile(r.dataFile, data, 0o644)
}

func (r *Repository) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /api/tasks", r.handleList)
	mux.HandleFunc("POST /api/tasks", r.handleCreate)
	mux.HandleFunc("PATCH /api/tasks/{id}", r.handlePatch)
	return mux
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func (r *Repository) handleList(w http.ResponseWriter, _ *http.Request) {
	r.mu.Lock()
	defer r.mu.Unlock()
	out := append([]model.Task(nil), r.tasks...)
	writeJSON(w, http.StatusOK, out)
}

func (r *Repository) handleCreate(w http.ResponseWriter, req *http.Request) {
	var body struct {
		Title string `json:"title"`
	}
	dec := json.NewDecoder(req.Body)
	dec.DisallowUnknownFields()
	if err := dec.Decode(&body); err != nil {
		http.Error(w, "invalid body", http.StatusBadRequest)
		return
	}
	title := strings.TrimSpace(body.Title)
	if title == "" {
		http.Error(w, "title is required", http.StatusBadRequest)
		return
	}

	r.mu.Lock()
	defer r.mu.Unlock()
	task := model.Task{ID: r.nextID, Title: title, Notes: "", Done: false, Version: 1}
	r.nextID++
	r.tasks = append(r.tasks, task)
	if err := r.saveLocked(); err != nil {
		http.Error(w, "failed to persist task", http.StatusInternalServerError)
		return
	}
	writeJSON(w, http.StatusCreated, task)
}

func (r *Repository) handlePatch(w http.ResponseWriter, req *http.Request) {
	id, err := strconv.Atoi(req.PathValue("id"))
	if err != nil {
		http.NotFound(w, req)
		return
	}
	var patch model.TaskPatch
	dec := json.NewDecoder(req.Body)
	dec.DisallowUnknownFields()
	if err := dec.Decode(&patch); err != nil {
		http.Error(w, "invalid patch", http.StatusBadRequest)
		return
	}

	r.mu.Lock()
	defer r.mu.Unlock()
	idx := -1
	for i := range r.tasks {
		if r.tasks[i].ID == id {
			idx = i
			break
		}
	}
	if idx == -1 {
		http.NotFound(w, req)
		return
	}
	task := r.tasks[idx]
	// Starter: only completion toggling is wired up. Title/notes edits are ignored.
	if patch.Done != nil {
		task.Done = *patch.Done
		task.Version++
	}
	r.tasks[idx] = task
	if err := r.saveLocked(); err != nil {
		http.Error(w, "failed to persist task", http.StatusInternalServerError)
		return
	}
	writeJSON(w, http.StatusOK, task)
}
