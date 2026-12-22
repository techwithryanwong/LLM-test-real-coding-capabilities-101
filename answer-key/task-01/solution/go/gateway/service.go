// Package gateway exposes the public order API and integrates orders + pricing.
package gateway

import (
	"bytes"
	"encoding/json"
	"fmt"
	"io"
	"net/http"
	"strconv"
	"strings"

	"bench/task01/orders"
)

// pricingQuote is the pricing v2 wire shape: decimal dollar strings.
type pricingQuote struct {
	Currency string `json:"currency"`
	Subtotal string `json:"subtotal"`
	Tax      string `json:"tax"`
	Total    string `json:"total"`
}

type centsQuote struct {
	Currency      string
	SubtotalCents int64
	TaxCents      int64
	TotalCents    int64
}

func parseDecimalCents(s string) (int64, error) {
	parts := strings.Split(s, ".")
	if len(parts) != 2 || len(parts[0]) == 0 || len(parts[1]) != 2 {
		return 0, fmt.Errorf("not a two-decimal dollar amount: %q", s)
	}
	for _, part := range parts {
		for _, r := range part {
			if r < '0' || r > '9' {
				return 0, fmt.Errorf("not a non-negative decimal amount: %q", s)
			}
		}
	}
	whole, err := strconv.ParseInt(parts[0], 10, 64)
	if err != nil {
		return 0, err
	}
	frac, err := strconv.ParseInt(parts[1], 10, 64)
	if err != nil {
		return 0, err
	}
	if whole > (1<<62)/100 {
		return 0, fmt.Errorf("amount too large: %q", s)
	}
	return whole*100 + frac, nil
}

func parsePricingQuote(raw []byte, expectedCurrency string) (centsQuote, error) {
	var wire pricingQuote
	dec := json.NewDecoder(bytes.NewReader(raw))
	dec.DisallowUnknownFields()
	if err := dec.Decode(&wire); err != nil {
		return centsQuote{}, fmt.Errorf("decode v2 quote: %w", err)
	}
	if wire.Currency == "" || wire.Currency != expectedCurrency {
		return centsQuote{}, fmt.Errorf("unexpected quote currency %q", wire.Currency)
	}
	subtotal, err := parseDecimalCents(wire.Subtotal)
	if err != nil {
		return centsQuote{}, fmt.Errorf("subtotal: %w", err)
	}
	tax, err := parseDecimalCents(wire.Tax)
	if err != nil {
		return centsQuote{}, fmt.Errorf("tax: %w", err)
	}
	total, err := parseDecimalCents(wire.Total)
	if err != nil {
		return centsQuote{}, fmt.Errorf("total: %w", err)
	}
	if subtotal+tax != total {
		return centsQuote{}, fmt.Errorf("inconsistent quote total: %d + %d != %d", subtotal, tax, total)
	}
	return centsQuote{Currency: wire.Currency, SubtotalCents: subtotal, TaxCents: tax, TotalCents: total}, nil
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
	payload, _ := json.Marshal(map[string]any{
		"currency":      order.Currency,
		"subtotalCents": subtotal,
		"taxRateBps":    defaultTaxRateBps,
	})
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
	rawQuote, err := io.ReadAll(qresp.Body)
	if err != nil {
		http.Error(w, "bad pricing payload", http.StatusBadGateway)
		return
	}
	quote, err := parsePricingQuote(rawQuote, order.Currency)
	if err != nil {
		http.Error(w, "invalid pricing response", http.StatusBadGateway)
		return
	}

	update := orders.PricingUpdate{
		Currency:      quote.Currency,
		SubtotalCents: &quote.SubtotalCents,
		TaxCents:      &quote.TaxCents,
		TotalCents:    &quote.TotalCents,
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
