package app_test

import (
	"encoding/json"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"testing"

	"bench/task04/app"
)

func TestBaselineHealthAndCatalog(t *testing.T) {
	a, err := app.New(filepath.Join(t.TempDir(), "not-created-yet.json"))
	if err != nil {
		t.Fatalf("New: %v", err)
	}
	srv := httptest.NewServer(a.Handler())
	defer srv.Close()

	resp, err := http.Get(srv.URL + "/health")
	if err != nil {
		t.Fatalf("GET /health: %v", err)
	}
	resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("GET /health status = %d", resp.StatusCode)
	}

	resp, err = http.Get(srv.URL + "/api/items")
	if err != nil {
		t.Fatalf("GET /api/items: %v", err)
	}
	defer resp.Body.Close()
	if resp.StatusCode != http.StatusOK {
		t.Fatalf("GET /api/items status = %d", resp.StatusCode)
	}
	var items []app.Item
	if err := json.NewDecoder(resp.Body).Decode(&items); err != nil {
		t.Fatalf("decode items: %v", err)
	}
	if len(items) != 6 {
		t.Fatalf("catalog length = %d, want 6", len(items))
	}
	if items[3].ID != "sku-4" || !items[3].Archived {
		t.Fatalf("expected sku-4 to be archived, got %+v", items[3])
	}
}
