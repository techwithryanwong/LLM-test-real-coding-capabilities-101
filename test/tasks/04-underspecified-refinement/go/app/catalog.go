package app

import "sync"

// Item is the public catalog item shape.
type Item struct {
	ID         string `json:"id"`
	Name       string `json:"name"`
	PriceCents int64  `json:"priceCents"`
	Archived   bool   `json:"archived"`
}

// Catalog is a concurrency-safe in-memory catalog. Tests may archive items at runtime.
type Catalog struct {
	mu    sync.RWMutex
	items map[string]Item
	order []string
}

func DefaultCatalog() []Item {
	return []Item{
		{ID: "sku-1", Name: "Mechanical Keyboard", PriceCents: 12900},
		{ID: "sku-2", Name: "USB-C Dock", PriceCents: 8900},
		{ID: "sku-3", Name: "Noise-Cancelling Headphones", PriceCents: 19900},
		{ID: "sku-4", Name: "Legacy Webcam", PriceCents: 4900, Archived: true},
		{ID: "sku-5", Name: "4K Monitor", PriceCents: 32900},
		{ID: "sku-6", Name: "Laptop Stand", PriceCents: 3900},
	}
}

func NewCatalog(items []Item) *Catalog {
	c := &Catalog{items: make(map[string]Item, len(items))}
	for _, item := range items {
		if _, exists := c.items[item.ID]; !exists {
			c.order = append(c.order, item.ID)
		}
		c.items[item.ID] = item
	}
	return c
}

func (c *Catalog) List() []Item {
	c.mu.RLock()
	defer c.mu.RUnlock()
	out := make([]Item, 0, len(c.order))
	for _, id := range c.order {
		out = append(out, c.items[id])
	}
	return out
}

func (c *Catalog) Get(id string) (Item, bool) {
	c.mu.RLock()
	defer c.mu.RUnlock()
	item, ok := c.items[id]
	return item, ok
}

func (c *Catalog) SetArchived(id string, archived bool) bool {
	c.mu.Lock()
	defer c.mu.Unlock()
	item, ok := c.items[id]
	if !ok {
		return false
	}
	item.Archived = archived
	c.items[id] = item
	return true
}
