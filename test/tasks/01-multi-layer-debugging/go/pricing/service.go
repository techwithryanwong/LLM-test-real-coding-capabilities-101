// Package pricing implements the internal pricing v2 HTTP service.
package pricing

import (
	"encoding/json"
	"fmt"
	"net/http"
)

type QuoteRequest struct {
	Currency      string `json:"currency"`
	SubtotalCents int64  `json:"subtotalCents"`
	TaxRateBps    int64  `json:"taxRateBps"`
}

// QuoteResponse is the v2 contract: decimal dollar strings, not cents.
type QuoteResponse struct {
	Currency string `json:"currency"`
	Subtotal string `json:"subtotal"`
	Tax      string `json:"tax"`
	Total    string `json:"total"`
}

func CentsToDecimal(cents int64) string {
	return fmt.Sprintf("%d.%02d", cents/100, cents%100)
}

func CalculateTaxCents(subtotalCents, taxRateBps int64) int64 {
	return (subtotalCents*taxRateBps + 5000) / 10000
}

func Handler() http.Handler {
	mux := http.NewServeMux()
	mux.HandleFunc("GET /health", func(w http.ResponseWriter, _ *http.Request) {
		w.WriteHeader(http.StatusOK)
	})
	mux.HandleFunc("POST /v2/quote", func(w http.ResponseWriter, r *http.Request) {
		var req QuoteRequest
		dec := json.NewDecoder(r.Body)
		dec.DisallowUnknownFields()
		if err := dec.Decode(&req); err != nil {
			http.Error(w, "invalid json", http.StatusBadRequest)
			return
		}
		if req.Currency == "" || req.SubtotalCents < 0 || req.TaxRateBps < 0 || req.TaxRateBps > 10000 {
			http.Error(w, "invalid quote request", http.StatusBadRequest)
			return
		}
		tax := CalculateTaxCents(req.SubtotalCents, req.TaxRateBps)
		resp := QuoteResponse{
			Currency: req.Currency,
			Subtotal: CentsToDecimal(req.SubtotalCents),
			Tax:      CentsToDecimal(tax),
			Total:    CentsToDecimal(req.SubtotalCents + tax),
		}
		w.Header().Set("Content-Type", "application/json")
		_ = json.NewEncoder(w).Encode(resp)
	})
	return mux
}
