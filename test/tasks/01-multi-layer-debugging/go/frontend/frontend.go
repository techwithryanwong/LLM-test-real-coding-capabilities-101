// Package frontend contains the view-model formatting used by the storefront.
package frontend

import (
	"fmt"
	"math"
)

// OrderView mirrors the JSON the browser receives from the gateway.
type OrderView struct {
	ID         string `json:"id"`
	Currency   string `json:"currency"`
	TotalCents *int64 `json:"totalCents,omitempty"`
}

// FormatTotal renders the amount shown in the cart. In JavaScript the same
// expression is `(order.totalCents / 100).toFixed(2)`, which yields "NaN" when
// the gateway omitted the field.
func FormatTotal(v OrderView) string {
	cents := math.NaN()
	if v.TotalCents != nil {
		cents = float64(*v.TotalCents)
	}
	return fmt.Sprintf("$%.2f", cents/100)
}
