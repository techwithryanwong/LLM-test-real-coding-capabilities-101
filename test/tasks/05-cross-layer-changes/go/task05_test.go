package task05_test

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"path/filepath"
	"strings"
	"sync/atomic"
	"testing"
	"time"

	"bench/task05/model"
	"bench/task05/server"
	"bench/task05/web"
)

func strptr(s string) *string { return &s }

func startBase(t *testing.T, dataFile string, wrap func(http.Handler) http.Handler) string {
	t.Helper()
	repo, err := server.NewRepository(dataFile)
	if err != nil {
		t.Fatalf("NewRepository: %v", err)
	}
	var h http.Handler = repo.Handler()
	if wrap != nil {
		h = wrap(h)
	}
	srv := httptest.NewServer(h)
	t.Cleanup(srv.Close)
	return srv.URL
}

func doRequest(t *testing.T, method, url string, body any) (int, []byte) {
	t.Helper()
	var reader io.Reader
	if body != nil {
		switch v := body.(type) {
		case string:
			reader = strings.NewReader(v)
		default:
			raw, err := json.Marshal(v)
			if err != nil {
				t.Fatalf("marshal body: %v", err)
			}
			reader = bytes.NewReader(raw)
		}
	}
	req, err := http.NewRequest(method, url, reader)
	if err != nil {
		t.Fatalf("new request: %v", err)
	}
	if body != nil {
		req.Header.Set("Content-Type", "application/json")
	}
	resp, err := http.DefaultClient.Do(req)
	if err != nil {
		t.Fatalf("%s %s: %v", method, url, err)
	}
	defer resp.Body.Close()
	out, _ := io.ReadAll(resp.Body)
	return resp.StatusCode, out
}

func decodeTask(t *testing.T, body []byte) model.Task {
	t.Helper()
	var task model.Task
	if err := json.Unmarshal(body, &task); err != nil {
		t.Fatalf("decode task: %v (body %s)", err, body)
	}
	return task
}

func listTasks(t *testing.T, base string) (int, []model.Task, []byte) {
	t.Helper()
	status, body := doRequest(t, http.MethodGet, base+"/api/tasks", nil)
	var tasks []model.Task
	_ = json.Unmarshal(body, &tasks)
	return status, tasks, body
}

func TestBackendEditValidationVersioningAndPersistence(t *testing.T) {
	dataFile := filepath.Join(t.TempDir(), "nested", "tasks.json")
	base := startBase(t, dataFile, nil)

	status, tasks, raw := listTasks(t, base)
	if status != 200 || len(tasks) != 0 || strings.TrimSpace(string(raw)) != "[]" {
		t.Fatalf("empty list = %d %s, want 200 []", status, raw)
	}

	status, body := doRequest(t, http.MethodPost, base+"/api/tasks", map[string]any{"title": "  Write report  "})
	if status != 201 {
		t.Fatalf("create status = %d, body %s", status, body)
	}
	created := decodeTask(t, body)
	if created.ID != 1 || created.Title != "Write report" || created.Notes != "" || created.Done || created.Version != 1 {
		t.Fatalf("created task = %+v", created)
	}
	for name, payload := range map[string]any{
		"blank title":   map[string]any{"title": "   "},
		"long title":    map[string]any{"title": strings.Repeat("x", 121)},
		"unknown field": map[string]any{"title": "Ok", "notes": "nope"},
	} {
		if status, _ := doRequest(t, http.MethodPost, base+"/api/tasks", payload); status != 400 {
			t.Errorf("POST %s status = %d, want 400", name, status)
		}
	}
	status, body = doRequest(t, http.MethodPost, base+"/api/tasks", map[string]any{"title": "Plan sprint"})
	if status != 201 {
		t.Fatalf("create second status = %d", status)
	}
	if second := decodeTask(t, body); second.ID != 2 {
		t.Fatalf("second task id = %d, want 2", second.ID)
	}

	// Title + notes edit.
	status, body = doRequest(t, http.MethodPatch, base+"/api/tasks/1", map[string]any{
		"title": "  Ship report  ",
		"notes": "Line 1\n  Line 2  ",
	})
	if status != 200 {
		t.Fatalf("PATCH edit status = %d, body %s", status, body)
	}
	task := decodeTask(t, body)
	if task.Title != "Ship report" || task.Notes != "Line 1\n  Line 2  " || task.Done || task.Version != 2 {
		t.Fatalf("task after title/notes edit = %+v", task)
	}

	// Partial done toggle keeps notes/title and increments version.
	status, body = doRequest(t, http.MethodPatch, base+"/api/tasks/1", map[string]any{"done": true})
	if status != 200 {
		t.Fatalf("PATCH done status = %d, body %s", status, body)
	}
	task = decodeTask(t, body)
	if !task.Done || task.Title != "Ship report" || task.Notes != "Line 1\n  Line 2  " || task.Version != 3 {
		t.Fatalf("task after done toggle = %+v", task)
	}

	// Clearing notes works.
	status, body = doRequest(t, http.MethodPatch, base+"/api/tasks/1", map[string]any{"notes": ""})
	if status != 200 {
		t.Fatalf("PATCH clear notes status = %d", status)
	}
	if task = decodeTask(t, body); task.Notes != "" || task.Title != "Ship report" || !task.Done || task.Version != 4 {
		t.Fatalf("task after clearing notes = %+v", task)
	}

	invalidPatches := map[string]any{
		"empty object":    map[string]any{},
		"unknown field":   map[string]any{"priority": 3},
		"blank title":     map[string]any{"title": "   "},
		"long title":      map[string]any{"title": strings.Repeat("x", 121)},
		"long notes":      map[string]any{"notes": strings.Repeat("n", 2001)},
		"wrong done type": map[string]any{"done": "yes"},
		"null title":      map[string]any{"title": nil},
	}
	for name, payload := range invalidPatches {
		if status, _ := doRequest(t, http.MethodPatch, base+"/api/tasks/1", payload); status != 400 {
			t.Errorf("PATCH %s status = %d, want 400", name, status)
		}
	}
	if status, _ := doRequest(t, http.MethodPatch, base+"/api/tasks/999", map[string]any{"notes": "x"}); status != 404 {
		t.Errorf("PATCH missing id status = %d, want 404", status)
	}
	if status, _ := doRequest(t, http.MethodPatch, base+"/api/tasks/not-a-number", map[string]any{"notes": "x"}); status != 404 {
		t.Errorf("PATCH non-numeric id status = %d, want 404", status)
	}
	_, tasks, _ = listTasks(t, base)
	if len(tasks) != 2 || tasks[0].Version != 4 || tasks[0].Title != "Ship report" || tasks[0].Notes != "" {
		t.Fatalf("invalid patches changed task state: %+v", tasks)
	}

	// Boundary lengths and Unicode code-point counting.
	status, body = doRequest(t, http.MethodPatch, base+"/api/tasks/2", map[string]any{
		"title": "Sprint planning",
		"notes": "Owner: Ada",
	})
	if status != 200 || decodeTask(t, body).Version != 2 {
		t.Fatalf("edit task 2 failed: %d %s", status, body)
	}
	status, body = doRequest(t, http.MethodPatch, base+"/api/tasks/2", map[string]any{
		"title": strings.Repeat("é", 120),
		"notes": strings.Repeat("n", 2000),
	})
	if status != 200 {
		t.Fatalf("boundary lengths should pass (120 unicode chars, 2000 notes): %d %s", status, body)
	}
	if got := decodeTask(t, body); got.Version != 3 || len([]rune(got.Title)) != 120 || len([]rune(got.Notes)) != 2000 {
		t.Fatalf("boundary task = version %d title chars %d notes chars %d", got.Version, len([]rune(got.Title)), len([]rune(got.Notes)))
	}

	// Restart: new repository/handler on the same file sees data and nextId.
	base2 := startBase(t, dataFile, nil)
	_, tasks, _ = listTasks(t, base2)
	if len(tasks) != 2 || tasks[0].ID != 1 || tasks[1].ID != 2 {
		t.Fatalf("tasks after restart = %+v", tasks)
	}
	if tasks[0].Title != "Ship report" || tasks[0].Notes != "" || !tasks[0].Done || tasks[0].Version != 4 {
		t.Fatalf("task 1 not persisted: %+v", tasks[0])
	}
	if tasks[1].Title != strings.Repeat("é", 120) || tasks[1].Version != 3 {
		t.Fatalf("task 2 not persisted: %+v", tasks[1])
	}
	status, body = doRequest(t, http.MethodPost, base2+"/api/tasks", map[string]any{"title": "Third task"})
	if status != 201 {
		t.Fatalf("create after restart status = %d", status)
	}
	if third := decodeTask(t, body); third.ID != 3 {
		t.Fatalf("new task id after restart = %d, want 3", third.ID)
	}
}

func TestFrontendStoreUIRefreshAndRollback(t *testing.T) {
	dataFile := filepath.Join(t.TempDir(), "tasks.json")
	base := startBase(t, dataFile, nil)
	for _, title := range []string{"Write report", "Plan sprint"} {
		if status, body := doRequest(t, http.MethodPost, base+"/api/tasks", map[string]any{"title": title}); status != 201 {
			t.Fatalf("seed task: %d %s", status, body)
		}
	}

	store := web.NewStore(base, nil)
	if err := store.Load(); err != nil {
		t.Fatalf("Load: %v", err)
	}
	if len(store.Tasks()) != 2 || store.Error() != "" {
		t.Fatalf("loaded state = %+v, err %q", store.Tasks(), store.Error())
	}
	// Snapshot isolation.
	snapshot := store.Tasks()
	snapshot[0].Title = "mutated outside"
	if store.Tasks()[0].Title != "Write report" {
		t.Fatalf("Tasks() returned mutable internal state")
	}

	maliciousNotes := "Include <b>Q3</b> & \"Q4\" <script>alert(1)</script>\nNext line"
	err := store.Edit(1, model.TaskPatch{
		Title: strptr("  Ship Q3 report  "),
		Notes: strptr(maliciousNotes),
	})
	if err != nil {
		t.Fatalf("Edit: %v", err)
	}
	if store.Error() != "" {
		t.Fatalf("Error after successful edit = %q", store.Error())
	}
	edited := store.Tasks()[0]
	if edited.Title != "Ship Q3 report" || edited.Notes != maliciousNotes || edited.Version != 2 {
		t.Fatalf("task after edit = %+v", edited)
	}

	html := web.Render(store.Tasks(), store.Error())
	for _, want := range []string{`data-task-notes="1"`, `data-task-title="1">Ship Q3 report</span>`, `&lt;script&gt;alert(1)&lt;/script&gt;`, `&lt;b&gt;Q3&lt;/b&gt;`, `&amp;`, `Next line`} {
		if !strings.Contains(html, want) {
			t.Errorf("rendered HTML missing %q:\n%s", want, html)
		}
	}
	for _, forbidden := range []string{"<script>alert(1)</script>", "<b>Q3</b>"} {
		if strings.Contains(html, forbidden) {
			t.Errorf("rendered HTML contains unescaped %q:\n%s", forbidden, html)
		}
	}

	// Page refresh: a brand-new store loads the persisted edit from the API.
	refreshed := web.NewStore(base, nil)
	if err := refreshed.Load(); err != nil {
		t.Fatalf("refresh Load: %v", err)
	}
	reloaded := refreshed.Tasks()[0]
	if reloaded.Title != "Ship Q3 report" || reloaded.Notes != maliciousNotes || reloaded.Version != 2 {
		t.Fatalf("fresh load did not see edit: %+v", reloaded)
	}

	// Forced API failure on task 2's PATCH: rollback, error state, UI error.
	failingBase := startBase(t, dataFile, func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			if r.Method == http.MethodPatch && r.URL.Path == "/api/tasks/2" {
				http.Error(w, "forced failure", http.StatusInternalServerError)
				return
			}
			next.ServeHTTP(w, r)
		})
	})
	failingStore := web.NewStore(failingBase, nil)
	if err := failingStore.Load(); err != nil {
		t.Fatalf("failing store Load: %v", err)
	}
	before := failingStore.Tasks()[1]
	err = failingStore.Edit(2, model.TaskPatch{Notes: strptr("should not stick")})
	if err == nil {
		t.Fatalf("Edit should fail on HTTP 500")
	}
	if failingStore.Error() == "" {
		t.Fatalf("Error() is empty after failed edit")
	}
	after := failingStore.Tasks()[1]
	if after != before {
		t.Fatalf("failed edit was not rolled back: before %+v after %+v", before, after)
	}
	failedHTML := web.Render(failingStore.Tasks(), failingStore.Error())
	if !strings.Contains(failedHTML, "data-store-error") || strings.Contains(failedHTML, "should not stick") {
		t.Fatalf("failed UI should show error and old state:\n%s", failedHTML)
	}
	fresh := web.NewStore(base, nil)
	if err := fresh.Load(); err != nil {
		t.Fatalf("fresh Load: %v", err)
	}
	if fresh.Tasks()[1].Notes != "" {
		t.Fatalf("failed edit leaked into server state: %+v", fresh.Tasks()[1])
	}

	// UI edge cases: empty state and escaped server error/title.
	emptyHTML := web.Render(nil, "")
	if !strings.Contains(emptyHTML, "data-empty-state") || strings.Contains(emptyHTML, "data-task-id=") {
		t.Fatalf("empty render wrong: %s", emptyHTML)
	}
	errorHTML := web.Render([]model.Task{{ID: 9, Title: `<img src=x onerror=alert(1)>`, Version: 1}}, `<script>boom</script>`)
	if strings.Contains(errorHTML, "<script>boom</script>") || strings.Contains(errorHTML, "<img src=x") {
		t.Fatalf("UI did not escape dynamic content: %s", errorHTML)
	}
	if !strings.Contains(errorHTML, "data-store-error") || !strings.Contains(errorHTML, "data-task-notes=\"9\"") {
		t.Fatalf("UI missing error or notes marker: %s", errorHTML)
	}
}

func TestFrontendOptimisticUpdateBeforeResponse(t *testing.T) {
	dataFile := filepath.Join(t.TempDir(), "tasks.json")
	seedBase := startBase(t, dataFile, nil)
	if status, body := doRequest(t, http.MethodPost, seedBase+"/api/tasks", map[string]any{"title": "Optimistic task"}); status != 201 {
		t.Fatalf("seed: %d %s", status, body)
	}

	patchArrived := make(chan struct{})
	release := make(chan struct{})
	var once int32
	base := startBase(t, dataFile, func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			if r.Method == http.MethodPatch && atomic.CompareAndSwapInt32(&once, 0, 1) {
				close(patchArrived)
				<-release
			}
			next.ServeHTTP(w, r)
		})
	})
	store := web.NewStore(base, nil)
	if err := store.Load(); err != nil {
		t.Fatalf("Load: %v", err)
	}
	done := make(chan error, 1)
	go func() {
		done <- store.Edit(1, model.TaskPatch{Notes: strptr("optimistic note")})
	}()
	select {
	case <-patchArrived:
	case <-time.After(2 * time.Second):
		t.Fatalf("PATCH never reached the server wrapper")
	}
	if got := store.Tasks()[0].Notes; got != "optimistic note" {
		close(release)
		t.Fatalf("local state before response = %q, want optimistic note", got)
	}
	close(release)
	if err := <-done; err != nil {
		t.Fatalf("Edit: %v", err)
	}
	if got := store.Tasks()[0].Notes; got != "optimistic note" {
		t.Fatalf("local state after response = %q", got)
	}
}

func TestFrontendSameTaskOrderingAndRefreshConsistency(t *testing.T) {
	dataFile := filepath.Join(t.TempDir(), "tasks.json")
	seedBase := startBase(t, dataFile, nil)
	if status, body := doRequest(t, http.MethodPost, seedBase+"/api/tasks", map[string]any{"title": "Ordering task"}); status != 201 {
		t.Fatalf("seed: %d %s", status, body)
	}

	patches := int32(0)
	firstArrived := make(chan struct{})
	base := startBase(t, dataFile, func(next http.Handler) http.Handler {
		return http.HandlerFunc(func(w http.ResponseWriter, r *http.Request) {
			if r.Method == http.MethodPatch && atomic.AddInt32(&patches, 1) == 1 {
				close(firstArrived)
				time.Sleep(150 * time.Millisecond)
			}
			next.ServeHTTP(w, r)
		})
	})
	store := web.NewStore(base, nil)
	if err := store.Load(); err != nil {
		t.Fatalf("Load: %v", err)
	}

	firstDone := make(chan error, 1)
	go func() {
		firstDone <- store.Edit(1, model.TaskPatch{Notes: strptr("first edit")})
	}()
	select {
	case <-firstArrived:
	case <-time.After(2 * time.Second):
		t.Fatalf("first PATCH never arrived")
	}

	secondDone := make(chan error, 1)
	go func() {
		secondDone <- store.Edit(1, model.TaskPatch{Notes: strptr("second edit")})
	}()
	// Give an unserialized implementation time to race the second PATCH ahead.
	time.Sleep(25 * time.Millisecond)

	if err := <-firstDone; err != nil {
		t.Fatalf("first Edit: %v", err)
	}
	if err := <-secondDone; err != nil {
		t.Fatalf("second Edit: %v", err)
	}
	if got := store.Tasks()[0].Notes; got != "second edit" {
		t.Fatalf("local notes = %q, want second edit", got)
	}

	// A fresh store against a restarted handler simulates a page refresh and
	// must see the last user intent.
	restartedBase := startBase(t, dataFile, nil)
	refreshed := web.NewStore(restartedBase, nil)
	if err := refreshed.Load(); err != nil {
		t.Fatalf("refresh Load: %v", err)
	}
	if got := refreshed.Tasks()[0].Notes; got != "second edit" {
		t.Fatalf("persisted notes after refresh = %q, want second edit", got)
	}
	if got := refreshed.Tasks()[0].Version; got != 3 {
		t.Fatalf("persisted version = %d, want 3 (two edits after creation)", got)
	}
}
