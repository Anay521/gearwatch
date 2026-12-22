# Gearwatch

Compare outdoor gear prices across retailers, see 6-month price history, and know whether to buy now or wait.
Categories follow REI's menu: Camp & Hike, Climb, Run.

> **Status:** prototype. Prices are generated sample data until affiliate feeds are connected.

## Quick start

You need Python 3.10+, Docker and `make`.

```bash
cp .env.example .env
make setup      # virtualenv + dependencies
make db-up      # Postgres 16 in Docker
make seed       # schema + 23 products + 180 days of SAMPLE prices
make psql       # poke around
make web        # prototype UI at http://localhost:8000
```

Some queries to try in `make psql`:

```sql
-- Today's deals with the buy/wait verdict
SELECT brand, name, price_now, min_180, avg_180, verdict FROM product_stats ORDER BY pct_off DESC;

-- Price history for the chart (product 1)
SELECT captured_on, low_price FROM product_daily_low WHERE product_id = 1 ORDER BY captured_on;
```

## Layout

```
web/index.html            prototype UI (HTML, CSS and JS in one file; still uses in-browser sample data)
web/img/                 photos, with sources in SOURCES.md
db/schema.sql             Postgres schema + views (product_daily_low, product_stats)
db/seed.py                loads data/*.json; --no-prices skips sample history
data/*.json               catalog: retailers, categories, products, articles
scripts/export_catalog.js re-exports data/*.json from web/index.html
CLAUDE.md                 conventions, design tokens and roadmap for Claude Code
```

## Schema at a glance

- `retailers`, `categories` (sport › subcategory › leaf), `products`, `product_sizes`
- `listings`: one product at one store
- `price_snapshots`: one row per listing per day, which makes up the price history
- `articles`, `product_articles`: related REI Expert Advice links
- `alerts`: email + product + size + target price; size must exist for that product

## Roadmap

See CLAUDE.md. Next up: the feed importer (step 3).
