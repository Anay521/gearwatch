"""Load the Gearwatch catalog into Postgres and (optionally) fill it with sample price history.

Usage:
    python db/seed.py                 # catalog + 180 days of SAMPLE prices
    python db/seed.py --no-prices     # catalog only (use once real feeds are connected)

Reads DATABASE_URL from the environment (see .env.example).
"""
import argparse
import datetime as dt
import json
import os
import random
import re
import zlib
from pathlib import Path

import psycopg

ROOT = Path(__file__).resolve().parent.parent
DATA = ROOT / "data"
DAYS = 180


def slug(*parts: str) -> str:
    s = "--".join(parts).lower().replace("&", "and").replace("'", "")
    return re.sub(r"-{3,}", "--", re.sub(r"[^a-z0-9-]+", "-", s)).strip("-")


def load(name: str):
    return json.loads((DATA / name).read_text())


def seed_catalog(cur) -> dict:
    retailers = load("retailers.json")
    articles = load("articles.json")
    products = load("products.json")

    for r in retailers:
        cur.execute("INSERT INTO retailers (name) VALUES (%s)", (r["name"],))
    for a in articles:
        cur.execute(
            "INSERT INTO articles (key, kind, title, url, source) VALUES (%s,%s,%s,%s,%s)",
            (a["key"], a["kind"], a["title"], a["url"], a["source"]),
        )

    ids = {}
    for p in products:
        cur.execute(
            """INSERT INTO categories (sport, subcategory, leaf, slug) VALUES (%s,%s,%s,%s)
               ON CONFLICT (sport, subcategory, leaf) DO UPDATE SET slug = EXCLUDED.slug
               RETURNING id""",
            (p["sport"], p["subcategory"], p["leaf"], slug(p["sport"], p["subcategory"], p["leaf"])),
        )
        cat_id = cur.fetchone()[0]
        cur.execute(
            """INSERT INTO products (brand, name, category_id, list_price, footwear, newer_model_out, icon)
               VALUES (%s,%s,%s,%s,%s,%s,%s) RETURNING id""",
            (p["brand"], p["name"], cat_id, p["list_price"], p["footwear"], p["newer_model_out"], p["icon"]),
        )
        pid = cur.fetchone()[0]
        ids[pid] = p
        for i, s in enumerate(p["sizes"]):
            cur.execute("INSERT INTO product_sizes VALUES (%s,%s,%s)", (pid, s, i))
        for i, a in enumerate(p["articles"]):
            cur.execute(
                """INSERT INTO product_articles (product_id, article_id, features_product, sort_order)
                   SELECT %s, id, %s, %s FROM articles WHERE key = %s""",
                (pid, a["features_product"], i, a["key"]),
            )
    return ids


def seed_sample_prices(cur, products: dict) -> int:
    """SAMPLE DATA ONLY: random sales, two site-wide sale windows, clearance for replaced models."""
    cur.execute("SELECT id, name FROM retailers")
    retailers = cur.fetchall()
    today = dt.date.today()
    rows = 0
    for pid, p in products.items():
        rng = random.Random(pid * 977 + 13)
        for j, (rid, rname) in enumerate(retailers):
            if rname == "Running Warehouse" and not (p["sport"] == "run" and p["footwear"]):
                continue
            if rname == "Zappos" and not p["footwear"]:
                continue
            # Amazon and eBay are marketplaces: the sample data lists every product there (new only).
            if rname not in ("Running Warehouse", "Zappos", "Amazon", "eBay") and j > 0 and rng.random() > 0.8:
                continue
            cur.execute(
                "INSERT INTO listings (product_id, retailer_id) VALUES (%s,%s) RETURNING id", (pid, rid)
            )
            lid = cur.fetchone()[0]
            q = random.Random(zlib.crc32(f"{rname}:{pid}".encode()))  # deterministic across runs
            base = p["list_price"] * (0.98 + q.random() * 0.04)
            sale = 0
            depth = 0.0
            stock_p = 0.45 if p["newer_model_out"] else 0.72
            batch = []
            for d in range(DAYS):
                if sale > 0:
                    sale -= 1
                elif q.random() < 0.022:
                    sale, depth = 5 + int(q.random() * 18), 0.1 + q.random() * 0.22
                f = 1 - depth if sale > 0 else 1
                if 38 <= d < 48 or 148 <= d < 156:
                    f = min(f, 0.78 + q.random() * 0.04)
                if p["newer_model_out"] and d > DAYS - 28:
                    f = min(f, 0.66 + q.random() * 0.06)
                price = max(1, round(base * f) - 0.05)
                stock = [s for s in p["sizes"] if q.random() < stock_p] or [p["sizes"][0]]
                day = today - dt.timedelta(days=DAYS - 1 - d)
                batch.append((lid, day, price, stock))
            cur.executemany(
                "INSERT INTO price_snapshots (listing_id, captured_on, price, sizes_in_stock) VALUES (%s,%s,%s,%s)",
                batch,
            )
            rows += len(batch)
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-prices", action="store_true", help="load catalog only, no sample prices")
    args = ap.parse_args()

    url = os.environ.get("DATABASE_URL", "postgresql://gearwatch:gearwatch@localhost:5432/gearwatch")
    with psycopg.connect(url) as conn, conn.cursor() as cur:
        cur.execute((ROOT / "db" / "schema.sql").read_text())
        products = seed_catalog(cur)
        print(f"Loaded {len(products)} products")
        if not args.no_prices:
            n = seed_sample_prices(cur, products)
            print(f"Generated {n} SAMPLE price snapshots ({DAYS} days)")


if __name__ == "__main__":
    main()
