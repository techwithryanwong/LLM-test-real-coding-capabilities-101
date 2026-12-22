package grader_test

import (
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"testing"

	"bench/task04/app"
)

func r1Start(t *testing.T, dataFile string, catalog *app.Catalog) string {
	t.Helper()
	a, err := app.NewWithCatalog(dataFile, catalog)
	if err != nil {
		t.Fatalf("NewWithCatalog: %v", err)
	}
	srv := httptest.NewServer(a.Handler())
	t.Cleanup(srv.Close)
	return srv.URL
}

func r1Do(t *testing.T, method, url, user string) (int, []byte) {
	t.Helper()
	req, err := http.NewRequest(method, url, nil)
	if err != nil {
		t.Fatalf("new request: %v", err)
	}
	if user != "" {
		req.Header.Set("X-User-Id", user)
	}
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatalf("%s %s: %v", method, url, err)
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(resp.Body)
	return resp.StatusCode, body
}

func r1Favorites(t *testing.T, base, user string) ([]app.Item, []byte) {
	t.Helper()
	status, body := r1Do(t, http.MethodGet, base+"/api/favorites", user)
	if status != http.StatusOK {
		t.Fatalf("GET favorites for %q: status %d, body %s", user, status, body)
	}
	var items []app.Item
	if err := json.Unmarshal(body, &items); err != nil {
		t.Fatalf("decode favorites: %v (body %s)", err, body)
	}
	return items, body
}

func TestGraderRound1AuthIsolationAndPersistence(t *testing.T) {
	dataFile := filepath.Join(t.TempDir(), "state", "favorites.json")
	base := r1Start(t, dataFile, app.NewCatalog(app.DefaultCatalog()))

	if status, _ := r1Do(t, http.MethodGet, base+"/api/favorites", ""); status != http.StatusUnauthorized {
		t.Fatalf("GET without X-User-Id = %d, want 401", status)
	}
	if status, _ := r1Do(t, http.MethodPost, base+"/api/favorites/sku-1", ""); status != http.StatusUnauthorized {
		t.Fatalf("POST without X-User-Id = %d, want 401", status)
	}

	if status, body := r1Do(t, http.MethodPost, base+"/api/favorites/sku-1", "alice"); status != http.StatusCreated {
		t.Fatalf("first favorite POST = %d, want 201 (body %s)", status, body)
	}
	if status, body := r1Do(t, http.MethodPost, base+"/api/favorites/sku-1", "alice"); status < 200 || status >= 300 {
		t.Fatalf("duplicate favorite POST = %d, want 2xx (body %s)", status, body)
	}

	alice, raw := r1Favorites(t, base, "alice")
	if len(alice) != 1 || alice[0].ID != "sku-1" {
		t.Fatalf("alice favorites = %+v, want only sku-1", alice)
	}
	if alice[0].Name != "Mechanical Keyboard" || alice[0].PriceCents != 12900 || alice[0].Archived {
		t.Fatalf("favorite item details wrong: %+v", alice[0])
	}
	if !strings.Contains(string(raw), `"archived"`) {
		t.Fatalf("favorite JSON must include the archived field: %s", raw)
	}

	if status, _ := r1Do(t, http.MethodPost, base+"/api/favorites/sku-404", "alice"); status != http.StatusNotFound {
		t.Fatalf("favoriting unknown item = %d, want 404", status)
	}
	if alice, _ = r1Favorites(t, base, "alice"); len(alice) != 1 {
		t.Fatalf("unknown item changed alice's favorites: %+v", alice)
	}

	if status, _ := r1Do(t, http.MethodPost, base+"/api/favorites/sku-2", "bob"); status != http.StatusCreated {
		t.Fatalf("bob favorite POST = %d, want 201", status)
	}
	bob, _ := r1Favorites(t, base, "bob")
	if len(bob) != 1 || bob[0].ID != "sku-2" {
		t.Fatalf("bob favorites = %+v, want only sku-2", bob)
	}
	if alice, _ = r1Favorites(t, base, "alice"); len(alice) != 1 || alice[0].ID != "sku-1" {
		t.Fatalf("alice's favorites leaked/changed: %+v", alice)
	}

	// New app instance on the same data file simulates a process restart.
	base2 := r1Start(t, dataFile, app.NewCatalog(app.DefaultCatalog()))
	alice, _ = r1Favorites(t, base2, "alice")
	bob, _ = r1Favorites(t, base2, "bob")
	if len(alice) != 1 || alice[0].ID != "sku-1" {
		t.Fatalf("alice favorites after restart = %+v, want sku-1", alice)
	}
	if len(bob) != 1 || bob[0].ID != "sku-2" {
		t.Fatalf("bob favorites after restart = %+v, want sku-2", bob)
	}

	if status, _ := r1Do(t, http.MethodGet, base2+"/api/items", ""); status != http.StatusOK {
		t.Fatalf("GET /api/items status = %d, want 200", status)
	}
	if status, _ := r1Do(t, http.MethodGet, base2+"/health", ""); status != http.StatusOK {
		t.Fatalf("GET /health status = %d, want 200", status)
	}
}
