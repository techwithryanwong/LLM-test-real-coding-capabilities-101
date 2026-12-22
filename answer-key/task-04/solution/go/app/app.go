package app

import (
	"encoding/json"
	"errors"
	"fmt"
	"net/http"
	"net/url"
	"os"
	"path/filepath"
	"strconv"
	"strings"
	"sync"
)

// App owns the HTTP API and per-user favorite state.
type App struct {
	dataFile  string
	catalog   *Catalog
	mu        sync.Mutex
	favorites map[string][]string // user -> item IDs, oldest favorite first
}

type persistedState struct {
	Users map[string][]string `json:"users"`
}

func New(dataFile string) (*App, error) {
	return NewWithCatalog(dataFile, NewCatalog(DefaultCatalog()))
}

func NewWithCatalog(dataFile string, catalog *Catalog) (*App, error) {
	if catalog == nil {
		catalog = NewCatalog(DefaultCatalog())
	}
	a := &App{
		dataFile:  dataFile,
		catalog:   catalog,
		favorites: make(map[string][]string),
	}
	if err := a.load(); err != nil {
		return nil, err
	}
	return a, nil
}

func (a *App) load() error {
	if a.dataFile == "" {
		return nil
	}
	data, err := os.ReadFile(a.dataFile)
	if errors.Is(err, os.ErrNotExist) {
		return nil
	}
	if err != nil {
		return fmt.Errorf("read favorites: %w", err)
	}
	if len(strings.TrimSpace(string(data))) == 0 {
		return nil
	}
	var state persistedState
	if err := json.Unmarshal(data, &state); err != nil {
		return fmt.Errorf("decode favorites: %w", err)
	}
	if state.Users != nil {
		a.favorites = state.Users
	}
	return nil
}

// persistLocked atomically replaces the state file. Caller must hold a.mu.
func (a *App) persistLocked() error {
	if a.dataFile == "" {
		return nil
	}
	payload, err := json.MarshalIndent(persistedState{Users: a.favorites}, "", "  ")
	if err != nil {
		return err
	}
	dir := filepath.Dir(a.dataFile)
	if err := os.MkdirAll(dir, 0o755); err != nil {
		return err
	}
	tmp, err := os.CreateTemp(dir, ".favorites-*.tmp")
	if err != nil {
		return err
	}
	tmpName := tmp.Name()
	if _, err := tmp.Write(payload); err != nil {
		_ = tmp.Close()
		_ = os.Remove(tmpName)
		return err
	}
	if err := tmp.Close(); err != nil {
		_ = os.Remove(tmpName)
		return err
	}
	if err := os.Rename(tmpName, a.dataFile); err != nil {
		_ = os.Remove(tmpName)
		return err
	}
	return nil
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
	mux.HandleFunc("GET /api/favorites", a.handleListFavorites)
	mux.HandleFunc("POST /api/favorites/{itemId}", a.handleAddFavorite)
	mux.HandleFunc("DELETE /api/favorites/{itemId}", a.handleRemoveFavorite)
	return mux
}

func requireUser(w http.ResponseWriter, r *http.Request) (string, bool) {
	user := strings.TrimSpace(r.Header.Get("X-User-Id"))
	if user == "" {
		writeError(w, http.StatusUnauthorized, "missing X-User-Id header")
		return "", false
	}
	return user, true
}

func (a *App) handleListFavorites(w http.ResponseWriter, r *http.Request) {
	user, ok := requireUser(w, r)
	if !ok {
		return
	}
	limit, ok := parseQueryInt(r.URL.Query(), "limit", 20, 1, 100)
	if !ok {
		writeError(w, http.StatusBadRequest, "limit must be an integer between 1 and 100")
		return
	}
	offset, ok := parseQueryInt(r.URL.Query(), "offset", 0, 0, int(^uint(0)>>1))
	if !ok {
		writeError(w, http.StatusBadRequest, "offset must be a non-negative integer")
		return
	}

	a.mu.Lock()
	defer a.mu.Unlock()
	ids := a.favorites[user]
	views := make([]Item, 0, len(ids))
	for i := len(ids) - 1; i >= 0; i-- {
		item, found := a.catalog.Get(ids[i])
		if found {
			views = append(views, item)
		}
	}
	if offset >= len(views) {
		writeJSON(w, http.StatusOK, []Item{})
		return
	}
	end := offset + limit
	if end > len(views) {
		end = len(views)
	}
	writeJSON(w, http.StatusOK, views[offset:end])
}

func (a *App) handleAddFavorite(w http.ResponseWriter, r *http.Request) {
	user, ok := requireUser(w, r)
	if !ok {
		return
	}
	itemID := r.PathValue("itemId")
	item, found := a.catalog.Get(itemID)
	if !found {
		writeError(w, http.StatusNotFound, "item not found")
		return
	}
	if item.Archived {
		writeError(w, http.StatusConflict, "archived items cannot be favorited")
		return
	}

	a.mu.Lock()
	defer a.mu.Unlock()
	oldList := a.favorites[user]
	for _, id := range oldList {
		if id == itemID {
			writeJSON(w, http.StatusOK, map[string]any{"itemId": itemID, "favorite": true})
			return
		}
	}
	next := append(append([]string(nil), oldList...), itemID)
	a.favorites[user] = next
	if err := a.persistLocked(); err != nil {
		if len(oldList) == 0 {
			delete(a.favorites, user)
		} else {
			a.favorites[user] = oldList
		}
		writeError(w, http.StatusInternalServerError, "failed to persist favorite")
		return
	}
	writeJSON(w, http.StatusCreated, map[string]any{"itemId": itemID, "favorite": true})
}

func (a *App) handleRemoveFavorite(w http.ResponseWriter, r *http.Request) {
	user, ok := requireUser(w, r)
	if !ok {
		return
	}
	itemID := r.PathValue("itemId")

	a.mu.Lock()
	defer a.mu.Unlock()
	oldList := a.favorites[user]
	idx := -1
	for i, id := range oldList {
		if id == itemID {
			idx = i
			break
		}
	}
	if idx == -1 {
		w.WriteHeader(http.StatusNoContent)
		return
	}
	next := make([]string, 0, len(oldList)-1)
	next = append(next, oldList[:idx]...)
	next = append(next, oldList[idx+1:]...)
	if len(next) == 0 {
		delete(a.favorites, user)
	} else {
		a.favorites[user] = next
	}
	if err := a.persistLocked(); err != nil {
		a.favorites[user] = oldList
		writeError(w, http.StatusInternalServerError, "failed to persist favorite removal")
		return
	}
	w.WriteHeader(http.StatusNoContent)
}

func parseQueryInt(q url.Values, key string, def, min, max int) (int, bool) {
	values, present := q[key]
	if !present || len(values) == 0 {
		return def, true
	}
	raw := values[0]
	if raw == "" {
		return 0, false
	}
	for _, r := range raw {
		if r < '0' || r > '9' {
			return 0, false
		}
	}
	n, err := strconv.Atoi(raw)
	if err != nil || n < min || n > max {
		return 0, false
	}
	return n, true
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}

func writeError(w http.ResponseWriter, status int, msg string) {
	writeJSON(w, status, map[string]string{"error": msg})
}
