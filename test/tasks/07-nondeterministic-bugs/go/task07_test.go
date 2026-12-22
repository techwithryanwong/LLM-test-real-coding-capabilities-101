package task07_test

import (
	"context"
	"errors"
	"sync"
	"testing"
	"time"

	"bench/task07/service"
)

// syncStore keeps primary and replica in lockstep (no lag), with read counters.
type syncStore struct {
	mu           sync.Mutex
	primary      map[string]service.Record
	replica      map[string]service.Record
	gens         map[string]int64
	primaryReads int
	replicaReads int
}

func newSyncStore() *syncStore {
	return &syncStore{
		primary: make(map[string]service.Record),
		replica: make(map[string]service.Record),
		gens:    make(map[string]int64),
	}
}

func (m *syncStore) GetPrimary(_ context.Context, id string) (service.Record, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.primaryReads++
	rec, ok := m.primary[id]
	if !ok {
		return service.Record{}, service.ErrNotFound
	}
	return rec, nil
}

func (m *syncStore) GetReplica(_ context.Context, id string) (service.Record, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.replicaReads++
	rec, ok := m.replica[id]
	if !ok {
		return service.Record{}, service.ErrNotFound
	}
	return rec, nil
}

func (m *syncStore) Put(_ context.Context, id, name string) (service.Record, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.gens[id]++
	rec := service.Record{ID: id, Name: name, Generation: m.gens[id]}
	m.primary[id] = rec
	m.replica[id] = rec
	return rec, nil
}

func (m *syncStore) counts() (primary, replica int) {
	m.mu.Lock()
	defer m.mu.Unlock()
	return m.primaryReads, m.replicaReads
}

func TestCacheUsesReplicaAndCaches(t *testing.T) {
	store := newSyncStore()
	svc := service.New(store)
	ctx := context.Background()

	if _, err := svc.Update(ctx, "p1", "Ada"); err != nil {
		t.Fatalf("seed update: %v", err)
	}
	rec, err := svc.Get(ctx, "p1")
	if err != nil || rec.Generation != 1 || rec.Name != "Ada" {
		t.Fatalf("first Get = %+v, %v", rec, err)
	}
	primary, replica := store.counts()
	if replica != 1 || primary != 0 {
		t.Fatalf("cold Get reads primary=%d replica=%d, want primary=0 replica=1", primary, replica)
	}
	if rec, err = svc.Get(ctx, "p1"); err != nil || rec.Generation != 1 {
		t.Fatalf("cached Get = %+v, %v", rec, err)
	}
	if p2, r2 := store.counts(); p2 != primary || r2 != replica {
		t.Fatalf("cache hit performed I/O: primary %d->%d replica %d->%d", primary, p2, replica, r2)
	}

	if _, err := svc.Update(ctx, "p1", "Grace"); err != nil {
		t.Fatalf("update: %v", err)
	}
	rec, err = svc.Get(ctx, "p1")
	if err != nil || rec.Generation != 2 || rec.Name != "Grace" {
		t.Fatalf("Get after update = %+v, %v", rec, err)
	}
}

// laggingStore replicates only when catchUp is called.
type laggingStore struct {
	mu      sync.Mutex
	primary map[string]service.Record
	replica map[string]service.Record
	gens    map[string]int64
}

func newLaggingStore() *laggingStore {
	return &laggingStore{
		primary: make(map[string]service.Record),
		replica: make(map[string]service.Record),
		gens:    make(map[string]int64),
	}
}

func (m *laggingStore) GetPrimary(_ context.Context, id string) (service.Record, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	rec, ok := m.primary[id]
	if !ok {
		return service.Record{}, service.ErrNotFound
	}
	return rec, nil
}

func (m *laggingStore) GetReplica(_ context.Context, id string) (service.Record, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	rec, ok := m.replica[id]
	if !ok {
		return service.Record{}, service.ErrNotFound
	}
	return rec, nil
}

func (m *laggingStore) Put(_ context.Context, id, name string) (service.Record, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.gens[id]++
	rec := service.Record{ID: id, Name: name, Generation: m.gens[id]}
	m.primary[id] = rec
	return rec, nil
}

func (m *laggingStore) catchUp(id string) {
	m.mu.Lock()
	defer m.mu.Unlock()
	if rec, ok := m.primary[id]; ok {
		m.replica[id] = rec
	}
}

func TestLaggingReplicaFallsBackToPrimary(t *testing.T) {
	store := newLaggingStore()
	svc := service.New(store)
	ctx := context.Background()

	if _, err := svc.Update(ctx, "p1", "v1"); err != nil {
		t.Fatalf("update v1: %v", err)
	}
	// Replica has never seen the new record; service must fall back to primary.
	rec, err := svc.Get(ctx, "p1")
	if err != nil || rec.Generation != 1 || rec.Name != "v1" {
		t.Fatalf("Get with missing replica entry = %+v, %v", rec, err)
	}
	// Make replica see v1, then update to v2; replica is now one generation behind.
	store.catchUp("p1")
	if _, err := svc.Update(ctx, "p1", "v2"); err != nil {
		t.Fatalf("update v2: %v", err)
	}
	rec, err = svc.Get(ctx, "p1")
	if err != nil || rec.Generation != 2 || rec.Name != "v2" {
		t.Fatalf("Get with lagging replica = %+v, %v; want v2 gen 2", rec, err)
	}
	if rec, err = svc.Get(ctx, "p1"); err != nil || rec.Generation != 2 || rec.Name != "v2" {
		t.Fatalf("cached Get after fallback = %+v, %v", rec, err)
	}
	// Neither store has this id: not found must still surface.
	if _, err := svc.Get(ctx, "missing"); !errors.Is(err, service.ErrNotFound) {
		t.Fatalf("missing Get error = %v, want ErrNotFound", err)
	}
}

// gatedStore lets the test hold an in-flight replica read while an update lands.
type gatedStore struct {
	mu             sync.Mutex
	primary        map[string]service.Record
	replica        map[string]service.Record
	gens           map[string]int64
	replicaStarted chan struct{}
	releaseReplica chan struct{}
}

func (m *gatedStore) GetPrimary(_ context.Context, id string) (service.Record, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	rec, ok := m.primary[id]
	if !ok {
		return service.Record{}, service.ErrNotFound
	}
	return rec, nil
}

func (m *gatedStore) GetReplica(_ context.Context, id string) (service.Record, error) {
	select {
	case <-m.replicaStarted:
	default:
		close(m.replicaStarted)
	}
	<-m.releaseReplica
	m.mu.Lock()
	defer m.mu.Unlock()
	rec, ok := m.replica[id]
	if !ok {
		return service.Record{}, service.ErrNotFound
	}
	return rec, nil
}

func (m *gatedStore) Put(_ context.Context, id, name string) (service.Record, error) {
	m.mu.Lock()
	defer m.mu.Unlock()
	m.gens[id]++
	rec := service.Record{ID: id, Name: name, Generation: m.gens[id]}
	m.primary[id] = rec
	return rec, nil
}

func TestInflightReplicaFillCannotPoisonCacheAfterUpdate(t *testing.T) {
	store := &gatedStore{
		primary:        map[string]service.Record{"p1": {ID: "p1", Name: "old", Generation: 1}},
		replica:        map[string]service.Record{"p1": {ID: "p1", Name: "old", Generation: 1}},
		gens:           map[string]int64{"p1": 1},
		replicaStarted: make(chan struct{}),
		releaseReplica: make(chan struct{}),
	}
	svc := service.New(store)
	ctx := context.Background()

	resultCh := make(chan struct {
		rec service.Record
		err error
	}, 1)
	go func() {
		rec, err := svc.Get(ctx, "p1")
		resultCh <- struct {
			rec service.Record
			err error
		}{rec, err}
	}()

	select {
	case <-store.replicaStarted:
	case <-time.After(2 * time.Second):
		t.Fatalf("replica read never started")
	}

	if _, err := svc.Update(ctx, "p1", "new"); err != nil {
		close(store.releaseReplica)
		t.Fatalf("update during in-flight fill: %v", err)
	}
	// Release stale replica response (gen 1) after update completed (gen 2).
	close(store.releaseReplica)

	var got service.Record
	select {
	case res := <-resultCh:
		if res.err != nil {
			t.Fatalf("in-flight Get error: %v", res.err)
		}
		got = res.rec
	case <-time.After(2 * time.Second):
		t.Fatalf("in-flight Get did not finish")
	}
	if got.Generation != 2 || got.Name != "new" {
		t.Fatalf("in-flight Get returned stale %+v; want gen 2 'new'", got)
	}

	next, err := svc.Get(ctx, "p1")
	if err != nil || next.Generation != 2 || next.Name != "new" {
		t.Fatalf("Get after stale fill = %+v, %v; cache was poisoned", next, err)
	}
}

// scriptedStore scripts replica responses and lets the test control completion order.
type scriptedStore struct {
	mu       sync.Mutex
	primary  service.Record
	replies  []scriptedReply
	call     int
	started  []chan struct{}
	releases []chan struct{}
}

type scriptedReply struct {
	rec service.Record
	err error
}

func newScriptedStore(primary service.Record, replies ...scriptedReply) *scriptedStore {
	s := &scriptedStore{primary: primary, replies: replies}
	for range replies {
		s.started = append(s.started, make(chan struct{}))
		s.releases = append(s.releases, make(chan struct{}))
	}
	return s
}

func (m *scriptedStore) GetPrimary(_ context.Context, _ string) (service.Record, error) {
	return m.primary, nil
}

func (m *scriptedStore) GetReplica(_ context.Context, _ string) (service.Record, error) {
	m.mu.Lock()
	idx := m.call
	m.call++
	m.mu.Unlock()
	close(m.started[idx])
	<-m.releases[idx]
	reply := m.replies[idx]
	return reply.rec, reply.err
}

func (m *scriptedStore) Put(_ context.Context, _ string, _ string) (service.Record, error) {
	return m.primary, nil
}

func TestOutOfOrderConcurrentFillsKeepNewest(t *testing.T) {
	primary := service.Record{ID: "p1", Name: "newest", Generation: 2}
	store := newScriptedStore(primary,
		scriptedReply{rec: service.Record{ID: "p1", Name: "old", Generation: 1}},
		scriptedReply{rec: service.Record{ID: "p1", Name: "newest", Generation: 2}},
	)
	svc := service.New(store)
	ctx := context.Background()

	type res struct {
		rec service.Record
		err error
	}
	firstCh := make(chan res, 1)
	secondCh := make(chan res, 1)
	go func() {
		rec, err := svc.Get(ctx, "p1")
		firstCh <- res{rec, err}
	}()
	select {
	case <-store.started[0]:
	case <-time.After(2 * time.Second):
		t.Fatalf("first replica call never started")
	}
	go func() {
		rec, err := svc.Get(ctx, "p1")
		secondCh <- res{rec, err}
	}()
	select {
	case <-store.started[1]:
	case <-time.After(2 * time.Second):
		close(store.releases[0])
		t.Fatalf("second replica call never started; service must not hold its cache lock during store I/O")
	}

	// Second (newer) fill finishes first.
	close(store.releases[1])
	select {
	case r := <-secondCh:
		if r.err != nil || r.rec.Generation != 2 {
			close(store.releases[0])
			t.Fatalf("second Get = %+v, %v; want gen 2", r.rec, r.err)
		}
	case <-time.After(2 * time.Second):
		close(store.releases[0])
		t.Fatalf("second Get did not finish")
	}
	// First (older) fill finishes later; it must not return or cache stale data.
	close(store.releases[0])
	select {
	case r := <-firstCh:
		if r.err != nil || r.rec.Generation != 2 {
			t.Fatalf("stale-completing Get = %+v, %v; want gen 2 (monotonic reads)", r.rec, r.err)
		}
	case <-time.After(2 * time.Second):
		t.Fatalf("first Get did not finish")
	}
	rec, err := svc.Get(ctx, "p1")
	if err != nil || rec.Generation != 2 {
		t.Fatalf("final cached Get = %+v, %v; want gen 2", rec, err)
	}
}
