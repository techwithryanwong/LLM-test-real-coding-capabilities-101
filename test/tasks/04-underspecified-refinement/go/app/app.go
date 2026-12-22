package app

import (
	"encoding/json"
	"net/http"
)

// App owns the HTTP API. Add favorite persistence and routes here.
type App struct {
	dataFile string
	catalog  *Catalog
}

func New(dataFile string) (*App, error) {
	return NewWithCatalog(dataFile, NewCatalog(DefaultCatalog()))
}

func NewWithCatalog(dataFile string, catalog *Catalog) (*App, error) {
	if catalog == nil {
		catalog = NewCatalog(DefaultCatalog())
	}
	return &App{dataFile: dataFile, catalog: catalog}, nil
}

func (a *App) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusOK)
		_, _ = w.Write([]byte("ok"))
	})
	mux.HandleFunc("GET /api/items", func(w http.ResponseWriter, _ *http.Request) {
		writeJSON(w, http.StatusOK, a.catalog.List())
	})
	return mux
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}
