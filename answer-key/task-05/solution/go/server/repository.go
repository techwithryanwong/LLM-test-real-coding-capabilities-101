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
	"unicode/utf8"

	"bench/task05/model"
)

const (
	maxTitleRunes = 120
	maxNotesRunes = 2000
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

// saveLocked atomically replaces the persisted state. Caller must hold r.mu.
func (r *Repository) saveLocked() error {
	if r.dataFile == "" {
		return nil
	}
	dir := filepath.Dir(r.dataFile)
	if dir != "." {
		if err := os.MkdirAll(dir, 0o755); err != nil {
			return err
		}
	}
	data, err := json.MarshalIndent(persistedState{NextID: r.nextID, Tasks: r.tasks}, "", "  ")
	if err != nil {
		return err
	}
	tmp, err := os.CreateTemp(dir, ".tasks-*.tmp")
	if err != nil {
		return err
	}
	tmpName := tmp.Name()
	if _, err := tmp.Write(data); err != nil {
		_ = tmp.Close()
		_ = os.Remove(tmpName)
		return err
	}
	if err := tmp.Close(); err != nil {
		_ = os.Remove(tmpName)
		return err
	}
	if err := os.Rename(tmpName, r.dataFile); err != nil {
		_ = os.Remove(tmpName)
		return err
	}
	return nil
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

func writeErr(w http.ResponseWriter, status int, msg string) {
	writeJSON(w, status, map[string]string{"error": msg})
}

func (r *Repository) handleList(w http.ResponseWriter, _ *http.Request) {
	r.mu.Lock()
	defer r.mu.Unlock()
	out := make([]model.Task, len(r.tasks))
	copy(out, r.tasks)
	writeJSON(w, http.StatusOK, out)
}

func (r *Repository) handleCreate(w http.ResponseWriter, req *http.Request) {
	var body struct {
		Title *string `json:"title"`
	}
	dec := json.NewDecoder(req.Body)
	dec.DisallowUnknownFields()
	if err := dec.Decode(&body); err != nil || body.Title == nil {
		writeErr(w, http.StatusBadRequest, "invalid body")
		return
	}
	title := strings.TrimSpace(*body.Title)
	if title == "" {
		writeErr(w, http.StatusBadRequest, "title is required")
		return
	}
	if utf8.RuneCountInString(title) > maxTitleRunes {
		writeErr(w, http.StatusBadRequest, "title is too long")
		return
	}

	r.mu.Lock()
	defer r.mu.Unlock()
	task := model.Task{ID: r.nextID, Title: title, Notes: "", Done: false, Version: 1}
	prevNext := r.nextID
	r.nextID++
	r.tasks = append(r.tasks, task)
	if err := r.saveLocked(); err != nil {
		r.nextID = prevNext
		r.tasks = r.tasks[:len(r.tasks)-1]
		writeErr(w, http.StatusInternalServerError, "failed to persist task")
		return
	}
	writeJSON(w, http.StatusCreated, task)
}

func (r *Repository) handlePatch(w http.ResponseWriter, req *http.Request) {
	id, err := strconv.Atoi(req.PathValue("id"))
	if err != nil || id <= 0 {
		writeErr(w, http.StatusNotFound, "task not found")
		return
	}

	// Decode into raw fields so explicit nulls / wrong types are rejected rather
	// than silently treated as "not provided".
	var raw map[string]json.RawMessage
	dec := json.NewDecoder(req.Body)
	if err := dec.Decode(&raw); err != nil || raw == nil {
		writeErr(w, http.StatusBadRequest, "invalid patch")
		return
	}
	for key := range raw {
		switch key {
		case "title", "notes", "done":
		default:
			writeErr(w, http.StatusBadRequest, "unknown field")
			return
		}
	}
	if len(raw) == 0 {
		writeErr(w, http.StatusBadRequest, "no fields to update")
		return
	}

	var patch model.TaskPatch
	if v, ok := raw["title"]; ok {
		var title string
		if err := json.Unmarshal(v, &title); err != nil {
			writeErr(w, http.StatusBadRequest, "title must be a string")
			return
		}
		trimmed := strings.TrimSpace(title)
		if trimmed == "" {
			writeErr(w, http.StatusBadRequest, "title is required")
			return
		}
		if utf8.RuneCountInString(trimmed) > maxTitleRunes {
			writeErr(w, http.StatusBadRequest, "title is too long")
			return
		}
		patch.Title = &trimmed
	}
	if v, ok := raw["notes"]; ok {
		var notes string
		if err := json.Unmarshal(v, &notes); err != nil {
			writeErr(w, http.StatusBadRequest, "notes must be a string")
			return
		}
		if utf8.RuneCountInString(notes) > maxNotesRunes {
			writeErr(w, http.StatusBadRequest, "notes are too long")
			return
		}
		patch.Notes = &notes
	}
	if v, ok := raw["done"]; ok {
		var done bool
		if err := json.Unmarshal(v, &done); err != nil {
			writeErr(w, http.StatusBadRequest, "done must be a boolean")
			return
		}
		patch.Done = &done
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
		writeErr(w, http.StatusNotFound, "task not found")
		return
	}
	before := r.tasks[idx]
	task := before
	if patch.Title != nil {
		task.Title = *patch.Title
	}
	if patch.Notes != nil {
		task.Notes = *patch.Notes
	}
	if patch.Done != nil {
		task.Done = *patch.Done
	}
	task.Version++
	r.tasks[idx] = task
	if err := r.saveLocked(); err != nil {
		r.tasks[idx] = before
		writeErr(w, http.StatusInternalServerError, "failed to persist task")
		return
	}
	writeJSON(w, http.StatusOK, task)
}
