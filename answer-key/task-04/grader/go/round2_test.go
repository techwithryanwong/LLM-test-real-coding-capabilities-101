package grader_test

import (
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"reflect"
	"sort"
	"strings"
	"sync"
	"testing"
	"time"

	"bench/task04/app"
)

func r2Start(t *testing.T, dataFile string, catalog *app.Catalog) string {
	t.Helper()
	a, err := app.NewWithCatalog(dataFile, catalog)
	if err != nil {
		t.Fatalf("NewWithCatalog: %v", err)
	}
	srv := httptest.NewServer(a.Handler())
	t.Cleanup(srv.Close)
	return srv.URL
}

func r2DoRaw(method, url, user string) (int, []byte, error) {
	req, err := http.NewRequest(method, url, nil)
	if err != nil {
		return 0, nil, err
	}
	if user != "" {
		req.Header.Set("X-User-Id", user)
	}
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		return 0, nil, err
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(resp.Body)
	return resp.StatusCode, body, nil
}

func r2Do(t *testing.T, method, url, user string) (int, []byte) {
	t.Helper()
	status, body, err := r2DoRaw(method, url, user)
	if err != nil {
		t.Fatalf("%s %s: %v", method, url, err)
	}
	return status, body
}

func r2Favorites(t *testing.T, base, user string) ([]app.Item, []byte) {
	t.Helper()
	status, body := r2Do(t, http.MethodGet, base+"/api/favorites", user)
	if status != http.StatusOK {
		t.Fatalf("GET favorites for %q: status %d, body %s", user, status, body)
	}
	var items []app.Item
	if err := json.Unmarshal(body, &items); err != nil {
		t.Fatalf("decode favorites: %v (body %s)", err, body)
	}
	return items, body
}

func r2IDs(items []app.Item) []string {
	ids := make([]string, len(items))
	for i, item := range items {
		ids[i] = item.ID
	}
	return ids
}

func TestGraderRound2RemoveOrderingIsolationAndRestart(t *testing.T) {
	dataFile := filepath.Join(t.TempDir(), "nested", "state", "favorites.json")
	base := r2Start(t, dataFile, app.NewCatalog(app.DefaultCatalog()))

	if status, _ := r2Do(t, http.MethodDelete, base+"/api/favorites/sku-1", ""); status != http.StatusUnauthorized {
		t.Fatalf("DELETE without X-User-Id = %d, want 401", status)
	}
	for _, id := range []string{"sku-1", "sku-2", "sku-6"} {
		if status, body := r2Do(t, http.MethodPost, base+"/api/favorites/"+id, "alice"); status != http.StatusCreated {
			t.Fatalf("alice add %s = %d, want 201 (%s)", id, status, body)
		}
		time.Sleep(12 * time.Millisecond)
	}
	if status, _ := r2Do(t, http.MethodPost, base+"/api/favorites/sku-2", "bob"); status != http.StatusCreated {
		t.Fatalf("bob add sku-2 = %d, want 201", status)
	}

	alice, _ := r2Favorites(t, base, "alice")
	if got, want := r2IDs(alice), []string{"sku-6", "sku-2", "sku-1"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("alice order = %v, want newest-first %v", got, want)
	}

	// Duplicate POST must not reorder.
	if status, _ := r2Do(t, http.MethodPost, base+"/api/favorites/sku-1", "alice"); status < 200 || status >= 300 {
		t.Fatalf("duplicate POST status = %d, want 2xx", status)
	}
	alice, _ = r2Favorites(t, base, "alice")
	if got, want := r2IDs(alice), []string{"sku-6", "sku-2", "sku-1"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("duplicate POST changed order: %v, want %v", got, want)
	}

	// Idempotent delete, and deleting a non-favorite also returns 204.
	if status, _ := r2Do(t, http.MethodDelete, base+"/api/favorites/sku-2", "alice"); status != http.StatusNoContent {
		t.Fatalf("DELETE sku-2 = %d, want 204", status)
	}
	if status, _ := r2Do(t, http.MethodDelete, base+"/api/favorites/sku-2", "alice"); status != http.StatusNoContent {
		t.Fatalf("second DELETE sku-2 = %d, want 204", status)
	}
	if status, _ := r2Do(t, http.MethodDelete, base+"/api/favorites/sku-3", "alice"); status != http.StatusNoContent {
		t.Fatalf("DELETE non-favorite = %d, want 204", status)
	}
	alice, _ = r2Favorites(t, base, "alice")
	if got, want := r2IDs(alice), []string{"sku-6", "sku-1"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("alice after delete = %v, want %v", got, want)
	}
	bob, _ := r2Favorites(t, base, "bob")
	if got, want := r2IDs(bob), []string{"sku-2"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("bob favorites were affected by alice's delete: %v, want %v", got, want)
	}

	// Delete then re-add makes an item newest.
	if status, _ := r2Do(t, http.MethodDelete, base+"/api/favorites/sku-1", "alice"); status != http.StatusNoContent {
		t.Fatalf("DELETE sku-1 = %d, want 204", status)
	}
	time.Sleep(12 * time.Millisecond)
	if status, _ := r2Do(t, http.MethodPost, base+"/api/favorites/sku-1", "alice"); status != http.StatusCreated {
		t.Fatalf("re-add sku-1 = %d, want 201", status)
	}
	alice, _ = r2Favorites(t, base, "alice")
	if got, want := r2IDs(alice), []string{"sku-1", "sku-6"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("alice after re-add = %v, want %v", got, want)
	}

	// Restart preserves order and ownership.
	base2 := r2Start(t, dataFile, app.NewCatalog(app.DefaultCatalog()))
	alice, _ = r2Favorites(t, base2, "alice")
	if got, want := r2IDs(alice), []string{"sku-1", "sku-6"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("alice after restart = %v, want %v", got, want)
	}
	bob, _ = r2Favorites(t, base2, "bob")
	if got, want := r2IDs(bob), []string{"sku-2"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("bob after restart = %v, want %v", got, want)
	}
}

func TestGraderRound2ArchivedItems(t *testing.T) {
	dataFile := filepath.Join(t.TempDir(), "favorites.json")
	cat := app.NewCatalog(app.DefaultCatalog()) // sku-4 archived by default
	base := r2Start(t, dataFile, cat)

	if status, body := r2Do(t, http.MethodPost, base+"/api/favorites/sku-4", "alice"); status != http.StatusConflict {
		t.Fatalf("favorite archived sku-4 = %d, want 409 (body %s)", status, body)
	}
	alice, body := r2Favorites(t, base, "alice")
	if len(alice) != 0 || strings.TrimSpace(string(body)) != "[]" {
		t.Fatalf("alice favorites after rejected archived add = %s, want []", body)
	}

	if status, _ := r2Do(t, http.MethodPost, base+"/api/favorites/sku-5", "alice"); status != http.StatusCreated {
		t.Fatalf("favorite active sku-5 = %d, want 201", status)
	}
	if !cat.SetArchived("sku-5", true) {
		t.Fatalf("SetArchived(sku-5) failed")
	}
	alice, _ = r2Favorites(t, base, "alice")
	if len(alice) != 1 || alice[0].ID != "sku-5" || !alice[0].Archived {
		t.Fatalf("archived favorite should remain listed with archived=true, got %+v", alice)
	}
	if status, _ := r2Do(t, http.MethodPost, base+"/api/favorites/sku-5", "bob"); status != http.StatusConflict {
		t.Fatalf("bob favorite archived sku-5 = %d, want 409", status)
	}
	bob, body := r2Favorites(t, base, "bob")
	if len(bob) != 0 || strings.TrimSpace(string(body)) != "[]" {
		t.Fatalf("bob favorites = %s, want []", body)
	}

	// Restart with a catalog in which sku-5 is already archived.
	cat2 := app.NewCatalog(app.DefaultCatalog())
	cat2.SetArchived("sku-5", true)
	base2 := r2Start(t, dataFile, cat2)
	alice, _ = r2Favorites(t, base2, "alice")
	if len(alice) != 1 || alice[0].ID != "sku-5" || !alice[0].Archived {
		t.Fatalf("alice archived favorite after restart = %+v", alice)
	}
	if status, _ := r2Do(t, http.MethodDelete, base2+"/api/favorites/sku-5", "alice"); status != http.StatusNoContent {
		t.Fatalf("DELETE archived favorite = %d, want 204", status)
	}
	if status, _ := r2Do(t, http.MethodPost, base2+"/api/favorites/sku-5", "alice"); status != http.StatusConflict {
		t.Fatalf("re-add archived item = %d, want 409", status)
	}
}

func TestGraderRound2Pagination(t *testing.T) {
	items := make([]app.Item, 25)
	for i := range items {
		id := fmt.Sprintf("item-%02d", i)
		items[i] = app.Item{ID: id, Name: fmt.Sprintf("Item %02d", i), PriceCents: int64(100 + i)}
	}
	base := r2Start(t, filepath.Join(t.TempDir(), "favorites.json"), app.NewCatalog(items))
	for i := 0; i < 25; i++ {
		if status, body := r2Do(t, http.MethodPost, base+"/api/favorites/"+items[i].ID, "pager"); status != http.StatusCreated {
			t.Fatalf("add %s = %d, want 201 (%s)", items[i].ID, status, body)
		}
		time.Sleep(3 * time.Millisecond)
	}

	all, _ := r2Favorites(t, base, "pager")
	if len(all) != 20 || all[0].ID != "item-24" || all[19].ID != "item-05" {
		t.Fatalf("default page = %v (len %d), want 20 items item-24..item-05", r2IDs(all), len(all))
	}

	status, body := r2Do(t, http.MethodGet, base+"/api/favorites?limit=5&offset=2", "pager")
	if status != http.StatusOK {
		t.Fatalf("limit=5&offset=2 status = %d, body %s", status, body)
	}
	var page []app.Item
	if err := json.Unmarshal(body, &page); err != nil {
		t.Fatalf("decode page: %v", err)
	}
	if got, want := r2IDs(page), []string{"item-22", "item-21", "item-20", "item-19", "item-18"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("page limit=5 offset=2 = %v, want %v", got, want)
	}

	status, body = r2Do(t, http.MethodGet, base+"/api/favorites?limit=100&offset=23", "pager")
	if status != http.StatusOK {
		t.Fatalf("limit=100&offset=23 status = %d", status)
	}
	page = nil
	_ = json.Unmarshal(body, &page)
	if got, want := r2IDs(page), []string{"item-01", "item-00"}; !reflect.DeepEqual(got, want) {
		t.Fatalf("page limit=100 offset=23 = %v, want %v", got, want)
	}

	status, body = r2Do(t, http.MethodGet, base+"/api/favorites?offset=30", "pager")
	if status != http.StatusOK || strings.TrimSpace(string(body)) != "[]" {
		t.Fatalf("offset past end = %d %s, want 200 []", status, body)
	}

	for _, query := range []string{"limit=0", "limit=101", "limit=-1", "limit=abc", "limit=", "limit=1.5", "offset=-1", "offset=abc", "offset="} {
		status, body := r2Do(t, http.MethodGet, base+"/api/favorites?"+query, "pager")
		if status != http.StatusBadRequest {
			t.Errorf("GET favorites?%s = %d, want 400 (body %s)", query, status, body)
		}
	}
}

func TestGraderRound2ConcurrentFavorites(t *testing.T) {
	items := make([]app.Item, 12)
	for i := range items {
		items[i] = app.Item{ID: fmt.Sprintf("conc-%02d", i), Name: fmt.Sprintf("Concurrent %02d", i), PriceCents: int64(1000 + i)}
	}
	dataFile := filepath.Join(t.TempDir(), "favorites.json")
	base := r2Start(t, dataFile, app.NewCatalog(items))

	start := make(chan struct{})
	errs := make(chan error, len(items))
	var wg sync.WaitGroup
	for i := range items {
		wg.Add(1)
		go func(itemID string) {
			defer wg.Done()
			<-start
			status, body, err := r2DoRaw(http.MethodPost, base+"/api/favorites/"+itemID, "concurrent-user")
			if err != nil {
				errs <- fmt.Errorf("%s: %w", itemID, err)
				return
			}
			if status != http.StatusCreated {
				errs <- fmt.Errorf("%s: status %d body %s", itemID, status, body)
			}
		}(items[i].ID)
	}
	close(start)
	wg.Wait()
	close(errs)
	for err := range errs {
		t.Error(err)
	}

	checkAll := func(label, baseURL string) {
		t.Helper()
		got, _ := r2Favorites(t, baseURL, "concurrent-user")
		if len(got) != len(items) {
			t.Fatalf("%s: got %d favorites (%v), want %d", label, len(got), r2IDs(got), len(items))
		}
		ids := r2IDs(got)
		sort.Strings(ids)
		want := make([]string, len(items))
		for i := range items {
			want[i] = items[i].ID
		}
		sort.Strings(want)
		if !reflect.DeepEqual(ids, want) {
			t.Fatalf("%s: favorite IDs = %v, want %v", label, ids, want)
		}
	}
	checkAll("after concurrent requests", base)

	base2 := r2Start(t, dataFile, app.NewCatalog(items))
	checkAll("after restart", base2)
}
