package task01_test

import (
	"encoding/json"
	"io"
	"net/http"
	"net/http/httptest"
	"testing"

	"bench/task01/frontend"
	"bench/task01/gateway"
	"bench/task01/orders"
	"bench/task01/pricing"
)

type orderResponse struct {
	ID            string `json:"id"`
	Currency      string `json:"currency"`
	SubtotalCents *int64 `json:"subtotalCents"`
	TaxCents      *int64 `json:"taxCents"`
	TotalCents    *int64 `json:"totalCents"`
}

func seedOrder(store *orders.Store, id string, items ...orders.Item) {
	store.Seed(orders.Order{ID: id, Currency: "USD", Items: items})
}

func seed(store *orders.Store, id string, items ...orders.Item) {
	seedOrder(store, id, items...)
}

func startSystem(t *testing.T) (string, *orders.Store, func()) {
	t.Helper()
	store := orders.NewStore()
	pricingSrv := httptest.NewServer(pricing.Handler())
	ordersSrv := httptest.NewServer(orders.Handler(store))
	gw := gateway.New(ordersSrv.URL, pricingSrv.URL, nil)
	gwSrv := httptest.NewServer(gw.Handler())
	cleanup := func() {
		gwSrv.Close()
		ordersSrv.Close()
		pricingSrv.Close()
	}
	return gwSrv.URL, store, cleanup
}

func getOrder(t *testing.T, baseURL, id string) (int, orderResponse) {
	t.Helper()
	resp, err := http.Get(baseURL + "/api/orders/" + id)
	if err != nil {
		t.Fatalf("GET order: %v", err)
	}
	defer resp.Body.Close()
	body, _ := io.ReadAll(resp.Body)
	var out orderResponse
	_ = json.Unmarshal(body, &out)
	return resp.StatusCode, out
}

func TestFrontendShowsNaNWhenTotalIsMissing(t *testing.T) {
	if got := frontend.FormatTotal(frontend.OrderView{ID: "ord_1"}); got != "$NaN" {
		t.Fatalf("expected the reported symptom $NaN, got %q", got)
	}
}

func TestOrderTotalEndToEnd(t *testing.T) {
	baseURL, store, cleanup := startSystem(t)
	defer cleanup()

	seed(store, "ord_1001",
		orders.Item{Name: "Mechanical keyboard", UnitPriceCents: 1250, Quantity: 2},
		orders.Item{Name: "USB-C cable", UnitPriceCents: 999, Quantity: 1},
	)
	// subtotal 3499, 8.25% tax = 288.6675 -> 289, total 3788
	seed(store, "ord_1002",
		orders.Item{Name: "Display", UnitPriceCents: 199999, Quantity: 1},
	)
	// 199999 * 825 bps = 16499.9175 -> 16500, total 216499

	cases := []struct {
		id                   string
		subtotal, tax, total int64
		display              string
	}{
		{"ord_1001", 3499, 289, 3788, "$37.88"},
		{"ord_1002", 199999, 16500, 216499, "$2164.99"},
	}
	for _, tc := range cases {
		t.Run(tc.id, func(t *testing.T) {
			status, got := getOrder(t, baseURL, tc.id)
			if status != http.StatusOK {
				t.Fatalf("status = %d, want 200", status)
			}
			if got.Currency != "USD" {
				t.Fatalf("currency = %q, want USD", got.Currency)
			}
			if got.SubtotalCents == nil || *got.SubtotalCents != tc.subtotal {
				t.Fatalf("subtotalCents = %v, want %d", got.SubtotalCents, tc.subtotal)
			}
			if got.TaxCents == nil || *got.TaxCents != tc.tax {
				t.Fatalf("taxCents = %v, want %d", got.TaxCents, tc.tax)
			}
			if got.TotalCents == nil || *got.TotalCents != tc.total {
				t.Fatalf("totalCents = %v, want %d", got.TotalCents, tc.total)
			}

			stored, ok := store.Get(tc.id)
			if !ok || stored.TotalCents == nil || *stored.TotalCents != tc.total || stored.TaxCents == nil || *stored.TaxCents != tc.tax {
				t.Fatalf("orders service did not persist the pricing snapshot: %+v", stored)
			}
			rendered := frontend.FormatTotal(frontend.OrderView{ID: got.ID, Currency: got.Currency, TotalCents: got.TotalCents})
			if rendered != tc.display {
				t.Fatalf("frontend total = %q, want %q", rendered, tc.display)
			}
		})
	}
}

func TestUnknownOrderReturns404(t *testing.T) {
	baseURL, _, cleanup := startSystem(t)
	defer cleanup()
	status, _ := getOrder(t, baseURL, "missing")
	if status != http.StatusNotFound {
		t.Fatalf("status = %d, want 404", status)
	}
}

func TestMalformedPricingResponseIsRejected(t *testing.T) {
	payloads := map[string]string{
		"empty object":       `{}`,
		"missing tax":        `{"currency":"USD","subtotal":"34.99","total":"37.88"}`,
		"one decimal place":  `{"currency":"USD","subtotal":"34.9","tax":"2.89","total":"37.79"}`,
		"non numeric":        `{"currency":"USD","subtotal":"abc","tax":"2.89","total":"37.88"}`,
		"inconsistent total": `{"currency":"USD","subtotal":"34.99","tax":"2.89","total":"99.99"}`,
		"legacy cents":       `{"currency":"USD","subtotalCents":3499,"taxCents":289,"totalCents":3788}`,
	}
	for name, body := range payloads {
		t.Run(name, func(t *testing.T) {
			fakePricing := httptest.NewServer(http.HandlerFunc(func(w http.ResponseWriter, _ *http.Request) {
				w.Header().Set("Content-Type", "application/json")
				_, _ = io.WriteString(w, body)
			}))
			defer fakePricing.Close()

			store := orders.NewStore()
			oldSub, oldTax, oldTotal := int64(100), int64(8), int64(108)
			store.Seed(orders.Order{
				ID: "ord_bad", Currency: "USD",
				Items:         []orders.Item{{Name: "Old", UnitPriceCents: 100, Quantity: 1}},
				SubtotalCents: &oldSub, TaxCents: &oldTax, TotalCents: &oldTotal,
			})
			ordersSrv := httptest.NewServer(orders.Handler(store))
			defer ordersSrv.Close()
			gwSrv := httptest.NewServer(gateway.New(ordersSrv.URL, fakePricing.URL, nil).Handler())
			defer gwSrv.Close()

			status, _ := getOrder(t, gwSrv.URL, "ord_bad")
			if status != http.StatusBadGateway {
				t.Fatalf("status = %d, want 502 for %s", status, body)
			}
			stored, _ := store.Get("ord_bad")
			if stored.TotalCents == nil || *stored.TotalCents != 108 || stored.SubtotalCents == nil || *stored.SubtotalCents != 100 || stored.TaxCents == nil || *stored.TaxCents != 8 {
				t.Fatalf("invalid quote overwrote stored pricing: %+v", stored)
			}
		})
	}
}
