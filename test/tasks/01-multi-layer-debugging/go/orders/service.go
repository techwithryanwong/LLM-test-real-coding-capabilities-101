// Package orders owns order records and the latest persisted pricing snapshot.
package orders

import (
	"encoding/json"
	"net/http"
	"strings"
	"sync"
)

type Item struct {
	Name           string `json:"name"`
	UnitPriceCents int64  `json:"unitPriceCents"`
	Quantity       int    `json:"quantity"`
}

// Order is the internal record. Pricing fields are pointers/omitted so an
// absent field from an upstream response is not silently turned into zero.
type Order struct {
	ID            string `json:"id"`
	Currency      string `json:"currency"`
	Items         []Item `json:"items"`
	SubtotalCents *int64 `json:"subtotalCents,omitempty"`
	TaxCents      *int64 `json:"taxCents,omitempty"`
	TotalCents    *int64 `json:"totalCents,omitempty"`
}

type PricingUpdate struct {
	Currency      string `json:"currency"`
	SubtotalCents *int64 `json:"subtotalCents,omitempty"`
	TaxCents      *int64 `json:"taxCents,omitempty"`
	TotalCents    *int64 `json:"totalCents,omitempty"`
}

type Store struct {
	mu     sync.RWMutex
	orders map[string]*Order
}

func NewStore() *Store {
	return &Store{orders: map[string]*Order{}}
}

func (s *Store) Seed(o Order) {
	s.mu.Lock()
	defer s.mu.Unlock()
	clone := o
	clone.Items = append([]Item(nil), o.Items...)
	s.orders[o.ID] = &clone
}

func (s *Store) Get(id string) (Order, bool) {
	s.mu.RLock()
	defer s.mu.RUnlock()
	o, ok := s.orders[id]
	if !ok {
		return Order{}, false
	}
	clone := *o
	clone.Items = append([]Item(nil), o.Items...)
	return clone, true
}

func (s *Store) SetPricing(id string, p PricingUpdate) (Order, bool) {
	s.mu.Lock()
	defer s.mu.Unlock()
	o, ok := s.orders[id]
	if !ok {
		return Order{}, false
	}
	o.SubtotalCents = p.SubtotalCents
	o.TaxCents = p.TaxCents
	o.TotalCents = p.TotalCents
	if p.Currency != "" {
		o.Currency = p.Currency
	}
	clone := *o
	clone.Items = append([]Item(nil), o.Items...)
	return clone, true
}

func Handler(store *Store) http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusOK)
	})
	mux.HandleFunc("GET /orders/{id}", func(w http.ResponseWriter, r *http.Request) {
		o, ok := store.Get(r.PathValue("id"))
		if !ok {
			http.Error(w, "order not found", http.StatusNotFound)
			return
		}
		writeJSON(w, http.StatusOK, o)
	})
	mux.HandleFunc("PUT /orders/{id}/pricing", func(w http.ResponseWriter, r *http.Request) {
		var p PricingUpdate
		if err := json.NewDecoder(r.Body).Decode(&p); err != nil {
			http.Error(w, "invalid json", http.StatusBadRequest)
			return
		}
		o, ok := store.SetPricing(r.PathValue("id"), p)
		if !ok {
			http.Error(w, "order not found", http.StatusNotFound)
			return
		}
		writeJSON(w, http.StatusOK, o)
	})
	mux.HandleFunc("GET /orders/{id}/exists", func(w http.ResponseWriter, r *http.Request) {
		if _, ok := store.Get(strings.TrimSpace(r.PathValue("id"))); !ok {
			http.NotFound(w, r)
			return
		}
		w.WriteHeader(http.StatusOK)
	})
	return mux
}

func writeJSON(w http.ResponseWriter, status int, v any) {
	w.Header().Set("Content-Type", "application/json")
	w.WriteHeader(status)
	_ = json.NewEncoder(w).Encode(v)
}
