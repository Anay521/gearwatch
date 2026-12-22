-- PriceCrux database schema (PostgreSQL 14+)
-- Run: psql "$DATABASE_URL" -f db/schema.sql
-- Safe to re-run: drops and recreates everything.

BEGIN;

DROP VIEW  IF EXISTS product_stats, product_daily_low CASCADE;
DROP TABLE IF EXISTS alerts, product_articles, articles, price_snapshots,
                     listings, product_sizes, products, categories, retailers CASCADE;

-- Stores we compare (REI, Backcountry, ...)
CREATE TABLE retailers (
  id            serial PRIMARY KEY,
  name          text NOT NULL UNIQUE,
  website       text,
  affiliate_network text            -- 'avantlink', 'impact', 'amazon', NULL until approved
);

-- REI-style tree: sport > subcategory > leaf
-- e.g. Climb > Hardware > Belay & Rappel
CREATE TABLE categories (
  id         serial PRIMARY KEY,
  sport      text NOT NULL CHECK (sport IN ('camp','climb','run')),
  subcategory text NOT NULL,
  leaf       text NOT NULL,
  slug       text NOT NULL UNIQUE,  -- climb--hardware--belay-and-rappel
  UNIQUE (sport, subcategory, leaf)
);

CREATE TABLE products (
  id              serial PRIMARY KEY,
  brand           text NOT NULL,
  name            text NOT NULL,
  category_id     int  NOT NULL REFERENCES categories(id),
  list_price      numeric(10,2) NOT NULL CHECK (list_price > 0),   -- MSRP
  gtin            text UNIQUE,      -- UPC/EAN from feeds; main key for matching across stores
  footwear        boolean NOT NULL DEFAULT false,
  newer_model_out boolean NOT NULL DEFAULT false,
  icon            text,
  created_at      timestamptz NOT NULL DEFAULT now(),
  UNIQUE (brand, name)
);

CREATE TABLE product_sizes (
  product_id int  NOT NULL REFERENCES products(id) ON DELETE CASCADE,
  size       text NOT NULL,
  sort_order int  NOT NULL,
  PRIMARY KEY (product_id, size)
);

-- One product sold at one retailer
CREATE TABLE listings (
  id           serial PRIMARY KEY,
  product_id   int  NOT NULL REFERENCES products(id) ON DELETE CASCADE,
  retailer_id  int  NOT NULL REFERENCES retailers(id),
  retailer_sku text,               -- SKU from the retailer's datafeed
  url          text,               -- affiliate buy link once approved
  active       boolean NOT NULL DEFAULT true,
  UNIQUE (product_id, retailer_id)
);

-- The daily import writes one row per listing per day. This table IS the price history.
CREATE TABLE price_snapshots (
  listing_id     int  NOT NULL REFERENCES listings(id) ON DELETE CASCADE,
  captured_on    date NOT NULL,
  price          numeric(10,2) NOT NULL CHECK (price > 0),
  sizes_in_stock text[] NOT NULL DEFAULT '{}',
  PRIMARY KEY (listing_id, captured_on)
);
CREATE INDEX price_snapshots_date_idx ON price_snapshots (captured_on);

CREATE TABLE articles (
  id     serial PRIMARY KEY,
  key    text NOT NULL UNIQUE,
  kind   text NOT NULL,             -- 'Buying guide', 'Tested', 'Checklist', ...
  title  text NOT NULL,
  url    text NOT NULL UNIQUE CHECK (url LIKE 'https://%'),
  source text NOT NULL
);

CREATE TABLE product_articles (
  product_id       int NOT NULL REFERENCES products(id) ON DELETE CASCADE,
  article_id       int NOT NULL REFERENCES articles(id) ON DELETE CASCADE,
  features_product boolean NOT NULL DEFAULT false,   -- article reviews this exact product
  sort_order       int NOT NULL DEFAULT 0,
  PRIMARY KEY (product_id, article_id)
);

CREATE TABLE alerts (
  id           serial PRIMARY KEY,
  email        text NOT NULL,
  product_id   int  NOT NULL REFERENCES products(id) ON DELETE CASCADE,
  size         text NOT NULL,
  target_price numeric(10,2) NOT NULL CHECK (target_price > 0),
  created_at   timestamptz NOT NULL DEFAULT now(),
  triggered_at timestamptz,          -- set when the email goes out
  FOREIGN KEY (product_id, size) REFERENCES product_sizes(product_id, size)
);
CREATE INDEX alerts_open_idx ON alerts (product_id) WHERE triggered_at IS NULL;

-- Cheapest price across all retailers, per product per day (what the chart plots)
CREATE VIEW product_daily_low AS
SELECT l.product_id, s.captured_on, min(s.price) AS low_price
FROM price_snapshots s JOIN listings l ON l.id = s.listing_id
WHERE l.active
GROUP BY l.product_id, s.captured_on;

-- Today's price vs the last 180 days, plus the buy/wait/fair verdict
CREATE VIEW product_stats AS
WITH latest AS (SELECT max(captured_on) AS d FROM price_snapshots),
w AS (
  SELECT dl.* FROM product_daily_low dl, latest
  WHERE dl.captured_on > latest.d - 180
),
agg AS (
  SELECT product_id,
         min(low_price)            AS min_180,
         round(avg(low_price), 2)  AS avg_180,
         count(*)                  AS days_tracked
  FROM w GROUP BY product_id
),
now_p AS (
  SELECT w.product_id, w.low_price AS price_now
  FROM w, latest WHERE w.captured_on = latest.d
)
SELECT p.id AS product_id, p.brand, p.name, p.list_price,
       n.price_now, a.min_180, a.avg_180, a.days_tracked,
       round(1 - n.price_now / p.list_price, 3) AS pct_off,
       CASE WHEN n.price_now <= a.min_180 * 1.03 THEN 'buy'
            WHEN n.price_now >  a.avg_180 * 1.01 THEN 'wait'
            ELSE 'fair' END AS verdict
FROM products p
JOIN agg a   ON a.product_id = p.id
JOIN now_p n ON n.product_id = p.id;

COMMIT;
