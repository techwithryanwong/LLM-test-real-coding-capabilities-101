// Package model defines shared task shapes for API, store, and view layers.
package model

// Task is the task shape shared by backend responses and frontend state.
type Task struct {
	ID      int    `json:"id"`
	Title   string `json:"title"`
	Notes   string `json:"notes"`
	Done    bool   `json:"done"`
	Version int    `json:"version"`
}

// TaskPatch is a partial update. A nil pointer means the field was not provided.
type TaskPatch struct {
	Title *string `json:"title,omitempty"`
	Notes *string `json:"notes,omitempty"`
	Done  *bool   `json:"done,omitempty"`
}
