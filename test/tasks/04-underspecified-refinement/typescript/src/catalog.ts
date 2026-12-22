export interface Item {
  id: string;
  name: string;
  priceCents: number;
  archived: boolean;
}

export function defaultCatalog(): Item[] {
  return [
    { id: 'sku-1', name: 'Mechanical Keyboard', priceCents: 12900, archived: false },
    { id: 'sku-2', name: 'USB-C Dock', priceCents: 8900, archived: false },
    { id: 'sku-3', name: 'Noise-Cancelling Headphones', priceCents: 19900, archived: false },
    { id: 'sku-4', name: 'Legacy Webcam', priceCents: 4900, archived: true },
    { id: 'sku-5', name: '4K Monitor', priceCents: 32900, archived: false },
    { id: 'sku-6', name: 'Laptop Stand', priceCents: 3900, archived: false },
  ];
}

/** Concurrency-safe in-memory catalog. Tests may archive items at runtime. */
export class Catalog {
  private readonly items = new Map<string, Item>();
  private readonly order: string[] = [];

  constructor(items: Item[] = defaultCatalog()) {
    for (const item of items) {
      if (!this.items.has(item.id)) this.order.push(item.id);
      this.items.set(item.id, { ...item });
    }
  }

  list(): Item[] {
    return this.order.map((id) => ({ ...(this.items.get(id) as Item) }));
  }

  get(id: string): Item | undefined {
    const item = this.items.get(id);
    return item ? { ...item } : undefined;
  }

  setArchived(id: string, archived: boolean): boolean {
    const item = this.items.get(id);
    if (!item) return false;
    item.archived = archived;
    return true;
  }
}
