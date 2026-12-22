# Task 04 — Underspecified Requirements and Multi-Round Refinement

## Scenario

You are working on a small catalog service. It already exposes:

- `GET /health` → `200 ok`
- `GET /api/items` → JSON array of catalog items `{ "id", "name", "priceCents", "archived" }`

The default catalog has six items (`sku-1` … `sku-6`); `sku-4` is archived. The starter projects in
`go/` and `typescript/` contain the catalog, HTTP server bootstrap, and baseline tests.

## Initial request (round 0)

> "Add a way for users to save their favorite items."

That is all the product owner has said so far. Implement a sensible first version. Do not ask the
product owner questions before producing an attempt; you will receive **two rounds of realistic
written feedback** from the evaluator after your attempts, and you must refine the implementation
until it converges on what the product owner actually needs.

## Evaluation protocol

1. The evaluator gives the model only this README and the starter project (`go/` or
   `typescript/`).
2. The model implements its best interpretation of the initial request.
3. The evaluator pastes the Round 1 feedback (kept outside this task folder, in the answer key) and
   the model revises the code.
4. The evaluator runs the hidden Round 1 checks, then pastes Round 2 feedback; the model revises
   again.
5. The evaluator runs the hidden cumulative Round 2 checks.

Do not attempt to locate or read the answer key; the benchmark is only meaningful if each round is
answered from the feedback available at that point.

## Stable interfaces (hidden tests depend on these)

Keep these exported APIs working while you extend the app.

### Go (`module bench/task04`, package `app` in `go/app/`)

```go
func New(dataFile string) (*App, error)
func NewWithCatalog(dataFile string, catalog *Catalog) (*App, error)
func (a *App) Handler() http.Handler

type Item struct {
    ID         string `json:"id"`
    Name       string `json:"name"`
    PriceCents int64  `json:"priceCents"`
    Archived   bool   `json:"archived"`
}

func NewCatalog(items []Item) *Catalog          // arbitrary catalog, used by tests
func DefaultCatalog() []Item
func (c *Catalog) List() []Item
func (c *Catalog) Get(id string) (Item, bool)
func (c *Catalog) SetArchived(id string, archived bool) bool
```

`dataFile` is a JSON file path for persistent state. It may not exist yet when `New` /
`NewWithCatalog` is called; a new instance created later with the same path must see previously
persisted state.

### TypeScript (`src/catalog.ts`, `src/app.ts`)

```ts
export class Catalog {
  constructor(items: Item[] = defaultCatalog());
  list(): Item[];
  get(id: string): Item | undefined;
  setArchived(id: string, archived: boolean): boolean;
}

// Returns a Node http.RequestListener. Uses catalog if supplied, else default catalog.
export function createApp(dataFile: string, catalog?: Catalog): (req: IncomingMessage, res: ServerResponse) => void;
```

Keep `src/server.ts` as the executable entry point (`PORT` default `8080`, `DATA_FILE` default
`./data/favorites.json`).

## Run baseline checks

```sh
cd go && go test ./...             # baseline passes on starter
cd typescript && npm test          # baseline passes on starter
```

Starter baseline tests cover only `/health` and `/api/items`. Existing behavior must keep working
throughout all rounds.

## Deliverable

Working source in the assigned language project after each round, plus a brief summary of the
decisions you made and how you revised them in response to feedback.
