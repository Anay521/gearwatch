# Gearwatch

Compare outdoor gear prices across retailers, see six months of price history, and decide whether to buy now or wait.

> **Status: prototype.** All prices, stock levels and price history are generated sample data. Retailer feeds aren't connected yet. The related articles are real REI Expert Advice links.

**What the prototype does**

- Lists 23 products across Camp & Hike, Climb and Run, with search and sorting. Categories follow REI's site menu.
- Shows each product's price at up to 7 stores, with the sizes in stock.
- Charts the lowest price over 30, 90 or 180 days.
- Gives a verdict on today's price: good time to buy, fair, or consider waiting.
- Saves price alerts for a chosen size and target price. They stay in your browser; no emails are sent.

## Try the UI

Open [`web/index.html`](web/index.html) in a browser. There is nothing to install or build.

To serve it at <http://localhost:8000> instead:

```bash
make web                   # macOS / Linux
.\scripts\dev.ps1 web      # Windows
```

## Set up the database

The UI doesn't read from the database yet, so you only need this to work on the backend. You need Python 3.10+ and Docker.

**macOS / Linux** (also needs `make`, and `psql` for `make psql`)

```bash
cp .env.example .env
make setup      # create .venv and install dependencies
make db-up      # start Postgres 16 in Docker
make seed       # create the schema, load the catalog and 180 days of sample prices
make psql       # open a SQL shell
```

**Windows (PowerShell)**

Use `scripts/dev.ps1` instead of `make`. Docker Desktop must be installed and running for everything except `setup` and `web`. You don't need to install `psql`.

```powershell
.\scripts\dev.ps1 setup    # create .venv, install dependencies, create .env
.\scripts\dev.ps1 db-up    # start Postgres 16 in Docker and wait until it's ready
.\scripts\dev.ps1 seed     # create the schema, load the catalog and 180 days of sample prices
.\scripts\dev.ps1 psql     # open a SQL shell
```

If PowerShell refuses to run the script, use `powershell -ExecutionPolicy Bypass -File scripts\dev.ps1 setup`.

Two `make` targets have no script command. Run these instead:

```powershell
docker compose down                              # make db-down
.venv\Scripts\python db\seed.py --no-prices      # make seed-catalog
```

On macOS or Linux, if seeding fails with a connection error, Postgres is probably still starting. Wait a few seconds and run it again.

> **Seeding erases the database.** Every way of seeding, including catalog only, will drop and recreate every table, including alerts and price history.

### Configuration

`DATABASE_URL` sets the database connection. It defaults to the Docker database, `postgresql://gearwatch:gearwatch@localhost:5432/gearwatch`. `make` and `dev.ps1 seed` read it from `.env`; if you run `db/seed.py` directly, set it in your shell. `dev.ps1 psql` always opens the Docker database, whatever `DATABASE_URL` says.

### Example queries

```sql
-- Biggest discounts today, with the verdict
SELECT brand, name, price_now, min_180, avg_180, verdict
FROM product_stats
ORDER BY pct_off DESC;

-- Lowest price per day for one product
SELECT captured_on, low_price
FROM product_daily_low
WHERE product_id = 1
ORDER BY captured_on;
```

The database and the UI generate their sample prices separately, so their numbers won't match.

## How the verdict works

Today's lowest price across all stores is compared with the last 180 days. The first matching rule wins:

| Verdict | Rule |
|---|---|
| `buy` | Within 3% of the 180-day low |
| `wait` | More than 1% above the 180-day average |
| `fair` | Anything else |

## Project layout

| Path | Contents |
|---|---|
| `web/index.html` | The whole prototype UI: HTML, CSS and vanilla JS |
| `data/*.json` | Catalog: retailers, categories, products and articles |
| `db/schema.sql` | Postgres tables, plus the `product_daily_low` and `product_stats` views |
| `db/seed.py` | Loads the catalog and sample prices (`--no-prices` for the catalog only) |
| `scripts/dev.ps1` | Setup and run commands for Windows (the `Makefile` covers macOS and Linux) |
| `scripts/export_catalog.js` | Regenerates `data/*.json` from the UI |
| `CLAUDE.md` | Conventions, design system and full roadmap |

The main table is `price_snapshots`, which holds one row per listing per day. A listing is one product at one retailer. Those rows are the price history, so imports should add new days and never change past ones.

## Making changes

- **Catalog:** products are defined in `web/index.html`. After editing them, run `node scripts/export_catalog.js web/index.html data` (needs Node.js), then seed again.
- **Price data:** use affiliate feeds or APIs only. Don't scrape retailer sites.
- **Sample data:** keep it labeled as sample wherever it appears.

Read [`CLAUDE.md`](CLAUDE.md) before changing the UI. It covers the design tokens, accessibility rules and code conventions.

## Roadmap

- [x] Prototype UI
- [x] Postgres schema and seed script
- [ ] Feed importer, starting with a sample AvantLink-format CSV
- [ ] Product matching across retailers
- [ ] API (FastAPI)
- [ ] UI reading from the API instead of sample data
- [ ] Alert emails
- [ ] AvantLink application, once the site is live
