package grader_test

import (
	"context"
	"errors"
	"sync"
	"testing"
	"time"

	"bench/task07/service"
)

type graderStore struct {
	mu            sync.Mutex
	primary       map[string]service.Record
	replica       map[string]service.Record
	gens          map[string]int64
	replicaErrFor map[string]error
	primaryErrFor map[string]error
	primaryReads  int
	replicaReads  int
	putErr        error
	syncReplica   bool
}

func newGraderStore() *graderStore {
	return &graderStore{
		primary:       make(map[string]service.Record),
		replica:       make(map[string]service.Record),
		gens:          make(map[string]int64),
		replicaErrFor: make(map[string]error),
		primaryErrFor: make(map[string]error),
		syncReplica:   true,
	}
}

func (m *graderStore) GetPrimary(_ context.Context, id string) (service.Record, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.primaryReads++
	if err := m.primaryErrFor[id]; err != nil {
		return service.Record{}, err
	}
	rec, ok := m.primary[id]
	if !ok {
		return service.Record{}, service.ErrNotFound
	}
	return rec, nil
}

func (m *graderStore) GetReplica(_ context.Context, id string) (service.Record, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.replicaReads++
	if err := m.replicaErrFor[id]; err != nil {
		return service.Record{}, err
	}
	rec, ok := m.replica[id]
	if !ok {
		return service.Record{}, service.ErrNotFound
	}
	return rec, nil
}

func (m *graderStore) Put(_ context.Context, id, name string) (service.Record, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	if m.putErr != nil {
		return service.Record{}, m.putErr
	}
	m.gens[id]++
	rec := service.Record{ID: id, Name: name, Generation: m.gens[id]}
	m.primary[id] = rec
	if m.syncReplica {
		m.replica[id] = rec
	}
	return rec, nil
}

func (m *graderStore) counts() (int, int) {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.primaryReads, m.replicaReads
}

func TestGraderReplicaErrorsFallbackAndNoNegativeCache(t *testing.T) {
	ctx := context.Background()
	store := newGraderStore()
	svc := service.New(store)

	rec, err := svc.Update(ctx, "p1", "v1")
	if err != nil || rec.Generation != 1 {
		t.Fatalf("Update v1 = %+v, %v", rec, err)
	}
	if _, err := svc.Get(ctx, "p1"); err != nil { // warm cache gen1
		t.Fatalf("warm Get: %v", err)
	}
	rec, err = svc.Update(ctx, "p1", "v2") // gen2; cache invalidated, replica synced by default
	if err != nil || rec.Generation != 2 {
		t.Fatalf("Update v2 = %+v, %v", rec, err)
	}

	// 1. Arbitrary replica error -> fall back to primary and cache it.
	boom := errors.New("replica unavailable")
	store.mu.Lock()
	store.replicaErrFor["p1"] = boom
	store.mu.Unlock()
	got, err := svc.Get(ctx, "p1")
	if err != nil || got.Generation != 2 || got.Name != "v2" {
		t.Fatalf("Get with replica error = %+v, %v; want primary v2 gen2", got, err)
	}
	beforeP, beforeR := store.counts()
	if got, err = svc.Get(ctx, "p1"); err != nil || got.Generation != 2 {
		t.Fatalf("cached Get after fallback = %+v, %v", got, err)
	}
	if p, r := store.counts(); p != beforeP || r != beforeR {
		t.Fatalf("cache hit after primary fallback did I/O: primary %d->%d replica %d->%d", beforeP, p, beforeR, r)
	}

	// 2. Replica not found while primary has it -> primary.
	store.mu.Lock()
	store.replicaErrFor["p1"] = nil
	store.mu.Unlock()
	if _, err := svc.Update(ctx, "p1", "v3"); err != nil {
		t.Fatalf("Update v3: %v", err)
	}
	store.mu.Lock()
	delete(store.replica, "p1")
	store.mu.Unlock()
	got, err = svc.Get(ctx, "p1")
	if err != nil || got.Generation != 3 || got.Name != "v3" {
		t.Fatalf("Get with missing replica record = %+v, %v; want v3 gen3", got, err)
	}

	// 3. Both missing -> ErrNotFound; a later successful write works (no negative cache).
	if _, err := svc.Get(ctx, "ghost"); !errors.Is(err, service.ErrNotFound) {
		t.Fatalf("missing Get error = %v, want ErrNotFound", err)
	}
	if _, err := svc.Update(ctx, "ghost", "now-here"); err != nil {
		t.Fatalf("Update ghost: %v", err)
	}
	got, err = svc.Get(ctx, "ghost")
	if err != nil || got.Generation != 1 || got.Name != "now-here" {
		t.Fatalf("Get after creating ghost = %+v, %v", got, err)
	}

	// 4. Replica error for unknown id: primary also not found -> ErrNotFound.
	store.mu.Lock()
	store.replicaErrFor["nowhere"] = boom
	store.mu.Unlock()
	if _, err := svc.Get(ctx, "nowhere"); !errors.Is(err, service.ErrNotFound) {
		t.Fatalf("unknown id with replica error = %v, want ErrNotFound from primary", err)
	}
}

func TestGraderRepeatedUpdatesAndCacheHits(t *testing.T) {
	ctx := context.Background()
	store := newGraderStore()
	store.syncReplica = false // replica lags until explicitly caught up
	svc := service.New(store)

	for i := 1; i <= 4; i++ {
		name := []string{"v1", "v2", "v3", "v4"}[i-1]
		rec, err := svc.Update(ctx, "p1", name)
		if err != nil || rec.Generation != int64(i) {
			t.Fatalf("Update %s = %+v, %v", name, rec, err)
		}
	}
	// Replica still empty; replica-first call must fall back to primary at gen4.
	got, err := svc.Get(ctx, "p1")
	if err != nil || got.Generation != 4 || got.Name != "v4" {
		t.Fatalf("Get after 4 updates = %+v, %v; want v4 gen4", got, err)
	}
	beforeP, beforeR := store.counts()
	for i := 0; i < 5; i++ {
		if got, err = svc.Get(ctx, "p1"); err != nil || got.Generation != 4 {
			t.Fatalf("repeated cached Get = %+v, %v", got, err)
		}
	}
	if p, r := store.counts(); p != beforeP || r != beforeR {
		t.Fatalf("repeated Gets performed I/O: primary %d->%d replica %d->%d", beforeP, p, beforeR, r)
	}

	// Replica catches up to gen4, then a new update makes it lag by one again.
	store.mu.Lock()
	store.replica["p1"] = store.primary["p1"]
	store.mu.Unlock()
	if _, err := svc.Update(ctx, "p1", "v5"); err != nil {
		t.Fatalf("Update v5: %v", err)
	}
	got, err = svc.Get(ctx, "p1")
	if err != nil || got.Generation != 5 || got.Name != "v5" {
		t.Fatalf("Get with replica one behind = %+v, %v; want v5 gen5", got, err)
	}

	// A fresh service can use the caught-up replica (gen5) after catch-up.
	store.mu.Lock()
	store.replica["p1"] = store.primary["p1"]
	store.mu.Unlock()
	fresh := service.New(store)
	got, err = fresh.Get(ctx, "p1")
	if err != nil || got.Generation != 5 || got.Name != "v5" {
		t.Fatalf("fresh service Get = %+v, %v", got, err)
	}
}

type gateGraderStore struct {
	mu             sync.Mutex
	primary        map[string]service.Record
	replica        map[string]service.Record
	gens           map[string]int64
	started        chan struct{}
	release        chan struct{}
	sameIDSecond   bool
	replicaCounter int
}

func (m *gateGraderStore) GetPrimary(_ context.Context, id string) (service.Record, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	rec, ok := m.primary[id]
	if !ok {
		return service.Record{}, service.ErrNotFound
	}
	return rec, nil
}

func (m *gateGraderStore) GetReplica(_ context.Context, id string) (service.Record, error) {
	m.mu.Lock()
	m.replicaCounter++
	n := m.replicaCounter
	m.mu.Unlock()
	if n == 1 || (m.sameIDSecond && n == 2) {
		close(m.started)
		<-m.release
	}
	m.mu.Lock()
	defer m.mu.Unlock()
	rec, ok := m.replica[id]
	if !ok {
		return service.Record{}, service.ErrNotFound
	}
	return rec, nil
}

func (m *gateGraderStore) Put(_ context.Context, id, name string) (service.Record, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.gens[id]++
	rec := service.Record{ID: id, Name: name, Generation: m.gens[id]}
	m.primary[id] = rec
	return rec, nil
}

func TestGraderInflightFillAfterMultipleUpdates(t *testing.T) {
	ctx := context.Background()
	store := &gateGraderStore{
		primary: map[string]service.Record{"p1": {ID: "p1", Name: "old", Generation: 1}},
		replica: map[string]service.Record{"p1": {ID: "p1", Name: "old", Generation: 1}},
		gens:    map[string]int64{"p1": 1},
		started: make(chan struct{}),
		release: make(chan struct{}),
	}
	svc := service.New(store)

	firstCh := make(chan service.Record, 1)
	errCh := make(chan error, 1)
	go func() {
		rec, err := svc.Get(ctx, "p1")
		if err != nil {
			errCh <- err
			return
		}
		firstCh <- rec
	}()
	select {
	case <-store.started:
	case <-time.After(2 * time.Second):
		t.Fatalf("replica read never started")
	}
	if _, err := svc.Update(ctx, "p1", "v2"); err != nil {
		close(store.release)
		t.Fatalf("Update v2: %v", err)
	}
	if _, err := svc.Update(ctx, "p1", "v3"); err != nil {
		close(store.release)
		t.Fatalf("Update v3: %v", err)
	}
	close(store.release)

	select {
	case err := <-errCh:
		t.Fatalf("in-flight Get error: %v", err)
	case rec := <-firstCh:
		if rec.Generation != 3 || rec.Name != "v3" {
			t.Fatalf("in-flight Get = %+v; want v3 gen3", rec)
		}
	case <-time.After(2 * time.Second):
		t.Fatalf("in-flight Get did not finish")
	}
	got, err := svc.Get(ctx, "p1")
	if err != nil || got.Generation != 3 || got.Name != "v3" {
		t.Fatalf("Get after in-flight stale fill = %+v, %v; want v3 gen3", got, err)
	}
}

type scriptedGraderStore struct {
	mu       sync.Mutex
	primary  service.Record
	replies  []service.Record
	call     int
	started  []chan struct{}
	releases []chan struct{}
}

func newScriptedGraderStore(primary service.Record, replies ...service.Record) *scriptedGraderStore {
	s := &scriptedGraderStore{primary: primary, replies: replies}
	for range replies {
		s.started = append(s.started, make(chan struct{}))
		s.releases = append(s.releases, make(chan struct{}))
	}
	return s
}

func (m *scriptedGraderStore) GetPrimary(_ context.Context, _ string) (service.Record, error) {
	return m.primary, nil
}

func (m *scriptedGraderStore) GetReplica(_ context.Context, _ string) (service.Record, error) {
	m.mu.Lock()
	idx := m.call
	m.call++
	m.mu.Unlock()
	close(m.started[idx])
	<-m.releases[idx]
	return m.replies[idx], nil
}

func (m *scriptedGraderStore) Put(_ context.Context, _ string, _ string) (service.Record, error) {
	return m.primary, nil
}

func TestGraderThreeOutOfOrderFillsMonotonic(t *testing.T) {
	ctx := context.Background()
	primary := service.Record{ID: "p1", Name: "g3", Generation: 3}
	store := newScriptedGraderStore(primary,
		service.Record{ID: "p1", Name: "g1", Generation: 1},
		service.Record{ID: "p1", Name: "g2", Generation: 2},
		service.Record{ID: "p1", Name: "g3", Generation: 3},
	)
	svc := service.New(store)

	type res struct {
		rec service.Record
		err error
	}
	results := make(chan res, 3)
	for i := 0; i < 3; i++ {
		go func() {
			rec, err := svc.Get(ctx, "p1")
			results <- res{rec, err}
		}()
		select {
		case <-store.started[i]:
		case <-time.After(2 * time.Second):
			for j := i; j < 3; j++ {
				close(store.releases[j])
			}
			t.Fatalf("replica call %d never started concurrently (service may be holding a lock across I/O)", i)
		}
	}

	// Release newest first, then oldest, then middle.
	close(store.releases[2])
	select {
	case r := <-results:
		if r.err != nil || r.rec.Generation != 3 {
			for j := 0; j < 2; j++ {
				close(store.releases[j])
			}
			t.Fatalf("newest fill = %+v, %v", r.rec, r.err)
		}
	case <-time.After(2 * time.Second):
		t.Fatalf("newest fill did not finish")
	}
	close(store.releases[0])
	select {
	case r := <-results:
		if r.err != nil || r.rec.Generation != 3 {
			t.Fatalf("oldest fill completed late = %+v, %v; want gen3 (monotonic reads)", r.rec, r.err)
		}
	case <-time.After(2 * time.Second):
		t.Fatalf("oldest fill did not finish")
	}
	close(store.releases[1])
	select {
	case r := <-results:
		if r.err != nil || r.rec.Generation != 3 {
			t.Fatalf("middle fill completed late = %+v, %v; want gen3 (monotonic reads)", r.rec, r.err)
		}
	case <-time.After(2 * time.Second):
		t.Fatalf("middle fill did not finish")
	}

	got, err := svc.Get(ctx, "p1")
	if err != nil || got.Generation != 3 {
		t.Fatalf("final cache Get = %+v, %v; want gen3", got, err)
	}
	store.mu.Lock()
	calls := store.call
	store.mu.Unlock()
	if calls != 3 {
		t.Fatalf("replica calls = %d, want 3 (final Get must be a cache hit)", calls)
	}
}

func TestGraderNoLockAcrossStoreIOForDifferentIDs(t *testing.T) {
	ctx := context.Background()
	store := &gateGraderStore{
		primary: map[string]service.Record{
			"a": {ID: "a", Name: "A", Generation: 1},
			"b": {ID: "b", Name: "B", Generation: 1},
		},
		replica: map[string]service.Record{
			"a": {ID: "a", Name: "A", Generation: 1},
			"b": {ID: "b", Name: "B", Generation: 1},
		},
		gens:    map[string]int64{"a": 1, "b": 1},
		started: make(chan struct{}),
		release: make(chan struct{}),
	}
	svc := service.New(store)

	aCh := make(chan error, 1)
	go func() {
		_, err := svc.Get(ctx, "a")
		aCh <- err
	}()
	select {
	case <-store.started:
	case <-time.After(2 * time.Second):
		t.Fatalf("replica read for a never started")
	}

	bDone := make(chan service.Record, 1)
	bErr := make(chan error, 1)
	go func() {
		rec, err := svc.Get(ctx, "b")
		if err != nil {
			bErr <- err
			return
		}
		bDone <- rec
	}()
	select {
	case err := <-bErr:
		close(store.release)
		t.Fatalf("Get(b) error: %v", err)
	case rec := <-bDone:
		if rec.ID != "b" || rec.Name != "B" || rec.Generation != 1 {
			close(store.release)
			t.Fatalf("Get(b) = %+v", rec)
		}
	case <-time.After(500 * time.Millisecond):
		close(store.release)
		t.Fatalf("Get(b) blocked behind Get(a)'s replica I/O")
	}
	close(store.release)
	if err := <-aCh; err != nil {
		t.Fatalf("Get(a): %v", err)
	}
}

func TestGraderUpdateFailurePreservesCacheAndMinGeneration(t *testing.T) {
	ctx := context.Background()
	store := newGraderStore()
	store.syncReplica = false
	svc := service.New(store)

	if _, err := svc.Update(ctx, "p1", "v1"); err != nil {
		t.Fatalf("Update v1: %v", err)
	}
	got, err := svc.Get(ctx, "p1")
	if err != nil || got.Generation != 1 {
		t.Fatalf("Get v1 = %+v, %v", got, err)
	}

	putBoom := errors.New("primary write failed")
	store.mu.Lock()
	store.putErr = putBoom
	store.mu.Unlock()
	if _, err := svc.Update(ctx, "p1", "v2"); !errors.Is(err, putBoom) {
		t.Fatalf("failed Update error = %v, want %v", err, putBoom)
	}
	got, err = svc.Get(ctx, "p1")
	if err != nil || got.Generation != 1 || got.Name != "v1" {
		t.Fatalf("Get after failed update = %+v, %v; want cached v1 gen1", got, err)
	}

	store.mu.Lock()
	store.putErr = nil
	store.mu.Unlock()
	if _, err := svc.Update(ctx, "p1", "v2"); err != nil {
		t.Fatalf("Update v2 after clearing error: %v", err)
	}
	got, err = svc.Get(ctx, "p1")
	if err != nil || got.Generation != 2 || got.Name != "v2" {
		t.Fatalf("Get v2 = %+v, %v", got, err)
	}
}
