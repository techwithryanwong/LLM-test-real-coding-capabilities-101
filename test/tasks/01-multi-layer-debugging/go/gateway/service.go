// Package gateway exposes the public order API and integrates orders + pricing.
package gateway

import (
	"bytes"
	"encoding/json"
	"io"
	"net/http"
	"strings"

	"bench/task01/orders"
)

// legacyQuote is the pre-v2 shape. Decoding the v2 response into it succeeds:
// encoding/json ignores unknown fields, leaving the cents fields nil.
type legacyQuote struct {
	Currency      string `json:"currency"`
	SubtotalCents *int64 `json:"subtotalCents"`
	TaxCents      *int64 `json:"taxCents"`
	TotalCents    *int64 `json:"totalCents"`
}

type Gateway struct {
	ordersURL  string
	pricingURL string
	client     *http.Client
}

func New(ordersURL, pricingURL string, client *http.Client) *Gateway {
	if client == nil {
		client = http.DefaultClient
	}
	return &Gateway{
		ordersURL:  strings.TrimRight(ordersURL, "/"),
		pricingURL: strings.TrimRight(pricingURL, "/"),
		client:     client,
	}
}

func (g *Gateway) Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusOK)
	})
	mux.HandleFunc("GET /api/orders/{id}", g.getOrder)
	return mux
}

func (g *Gateway) getOrder(w http.ResponseWriter, r *http.Request) {
	id := r.PathValue("id")

	req, _ := http.NewRequestWithContext(r.Context(), http.MethodGet, g.ordersURL+"/orders/"+id, nil)
	resp, err := g.client.Do(req)
	if err != nil {
		http.Error(w, "orders service unavailable", http.StatusBadGateway)
		return
	}
	defer resp.Body.Close()
	if resp.StatusCode == http.StatusNotFound {
		http.Error(w, "order not found", http.StatusNotFound)
		return
	}
	if resp.StatusCode != http.StatusOK {
		http.Error(w, "orders service error", http.StatusBadGateway)
		return
	}
	var order orders.Order
	if err := json.NewDecoder(resp.Body).Decode(&order); err != nil {
		http.Error(w, "bad order payload", http.StatusBadGateway)
		return
	}

	var subtotal int64
	for _, it := range order.Items {
		subtotal += it.UnitPriceCents * int64(it.Quantity)
	}
	quoteReq := map[string]any{
		"currency":      order.Currency,
		"subtotalCents": subtotal,
		"taxRateBps":    defaultTaxRateBps,
	}
	payload, _ := json.Marshal(quoteReq)
	qreq, _ := http.NewRequestWithContext(r.Context(), http.MethodPost, g.pricingURL+"/v2/quote", bytes.NewReader(payload))
	qreq.Header.Set("Content-Type", "application/json")
	qresp, err := g.client.Do(qreq)
	if err != nil {
		http.Error(w, "pricing service unavailable", http.StatusBadGateway)
		return
	}
	defer qresp.Body.Close()
	if qresp.StatusCode != http.StatusOK {
		http.Error(w, "pricing service error", http.StatusBadGateway)
		return
	}
	// BUG: pricing v2 returns decimal dollar strings ("subtotal", "tax", "total").
	// Decoding into the legacy shape silently yields nil cents.
	var q legacyQuote
	if err := json.NewDecoder(qresp.Body).Decode(&q); err != nil {
		http.Error(w, "bad pricing payload", http.StatusBadGateway)
		return
	}
	update := orders.PricingUpdate{
		Currency:      q.Currency,
		SubtotalCents: q.SubtotalCents,
		TaxCents:      q.TaxCents,
		TotalCents:    q.TotalCents,
	}
	if update.Currency == "" {
		update.Currency = order.Currency
	}
	updated, status, err := g.putPricing(r, id, update)
	if err != nil {
		http.Error(w, err.Error(), status)
		return
	}
	w.Header().Set("Content-Type", "application/json")
	_, _ = w.Write(updated)
}

const defaultTaxRateBps int64 = 825

func (g *Gateway) putPricing(r *http.Request, id string, update orders.PricingUpdate) ([]byte, int, error) {
	body, _ := json.Marshal(update)
	preq, _ := http.NewRequestWithContext(r.Context(), http.MethodPut, g.ordersURL+"/orders/"+id+"/pricing", bytes.NewReader(body))
	preq.Header.Set("Content-Type", "application/json")
	presp, err := g.client.Do(preq)
	if err != nil {
		return nil, http.StatusBadGateway, errString("orders service unavailable")
	}
	defer presp.Body.Close()
	out, _ := io.ReadAll(presp.Body)
	if presp.StatusCode != http.StatusOK {
		if presp.StatusCode == http.StatusNotFound {
			return nil, http.StatusNotFound, errString("order not found")
		}
		return nil, http.StatusBadGateway, errString("failed to persist pricing")
	}
	return out, http.StatusOK, nil
}

type errString string

func (e errString) Error() string { return string(e) }
