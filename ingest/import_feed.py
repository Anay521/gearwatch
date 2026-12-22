"""Import one retailer's product feed (CSV) as today's prices.

Usage:
    python ingest/import_feed.py --retailer Backcountry data/sample_feeds/sample_backcountry.csv
    python ingest/import_feed.py --retailer Backcountry feed.csv --dry-run    # report only, save nothing

Matches rows to products already in the database, upserts listings, and writes one
price_snapshots row per listing for today. Running it again on the same day updates today's
row. Earlier days are never touched, and products are never created.

Reads DATABASE_URL from the environment (see .env.example).
"""
import argparse
import csv
import datetime as dt
import os
import re
import sys
import unicodedata
from decimal import Decimal

import psycopg

# Our field -> the feed's column header. Not checked against a real AvantLink feed yet:
# "Product Name" and "Sale Price" are guesses, and "Sizes In Stock" is made up for the samples.
COLUMNS = {
    "sku": "SKU",
    "brand": "Brand Name",
    "name": "Product Name",
    "retail_price": "Retail Price",
    "sale_price": "Sale Price",
    "url": "Buy Link",
    "sizes": "Sizes In Stock",
}
SIZE_SEPARATOR = "|"


class FeedError(Exception):
    """The feed cannot be imported. Nothing is saved."""


def normalize(text: str) -> str:
    text = re.sub("[®™©'’]", "", text).replace("&", " and ")
    text = unicodedata.normalize("NFKD", text)
    text = "".join(c for c in text if not unicodedata.combining(c)).casefold()
    return re.sub(r"[^a-z0-9]+", " ", text).strip()


def match_key(brand: str, name: str) -> tuple[str, str]:
    """Brand and name must both be identical once normalized. No fuzzy matching."""
    b, n = normalize(brand), normalize(name)
    return b, n.removeprefix(b + " ")


def parse_price(text: str) -> Decimal | None:
    text = text.removeprefix("$").replace(",", "")
    if not re.fullmatch(r"[0-9]{1,7}(\.[0-9]+)?", text):
        return None
    price = Decimal(text).quantize(Decimal("0.01"))
    return price if price > 0 else None


def current_price(row: dict) -> Decimal | None:
    retail, sale = parse_price(row["retail_price"]), parse_price(row["sale_price"])
    if retail and sale and sale < retail:
        return sale
    return retail


def read_feed(path: str) -> list[dict]:
    """Rows as {our field: text}, plus the line number for messages."""
    try:
        with open(path, encoding="utf-8-sig", newline="") as f:
            reader = csv.DictReader(f)
            missing = [c for c in COLUMNS.values() if c not in (reader.fieldnames or [])]
            if missing:
                raise FeedError(f"Missing column(s): {', '.join(missing)}")
            return [
                {"line": reader.line_num, **{k: (r[c] or "").strip() for k, c in COLUMNS.items()}}
                for r in reader
            ]
    except (OSError, UnicodeDecodeError, csv.Error) as e:
        raise FeedError(f"Could not read {path}: {e}") from e


def load_products(cur) -> dict:
    """Match key -> (product id, sizes in display order)."""
    cur.execute(
        """SELECT p.id, p.brand, p.name,
                  coalesce(array_agg(s.size ORDER BY s.sort_order) FILTER (WHERE s.size IS NOT NULL), '{}')
           FROM products p LEFT JOIN product_sizes s ON s.product_id = p.id
           GROUP BY p.id ORDER BY p.id"""
    )
    products = {}
    for pid, brand, name, sizes in cur:
        key = match_key(brand, name)
        if key in products:
            raise FeedError(f"Two products look the same to the matcher: {brand} {name}")
        products[key] = (pid, sizes)
    return products


def choose_rows(rows: list[dict], products: dict) -> tuple[dict, list[str], int]:
    """Pick one row per product, the cheapest. Returns (chosen, notes, rows skipped)."""
    chosen, notes, skipped = {}, [], 0
    for row in rows:
        label = f"line {row['line']}: {row['brand']} {row['name']}"
        product = products.get(match_key(row["brand"], row["name"]))
        if product is None:
            notes.append(f"skipped, no matching product - {label}")
            skipped += 1
            continue
        price = current_price(row)
        if price is None:
            notes.append(f"skipped, no valid price - {label}")
            skipped += 1
            continue

        pid, known_sizes = product
        in_feed = [s.strip() for s in row["sizes"].split(SIZE_SEPARATOR) if s.strip()]
        unknown = [s for s in in_feed if s not in known_sizes]
        if unknown:
            notes.append(f"ignored unknown size(s) {', '.join(unknown)} - {label}")

        if pid in chosen:
            notes.append(f"duplicate product, kept the cheapest row - {label}")
            skipped += 1
            if price >= chosen[pid]["price"]:
                continue
        chosen[pid] = {
            "price": price,
            "sku": row["sku"] or None,
            "url": row["url"] if row["url"].startswith(("https://", "http://")) else None,
            "sizes": [s for s in known_sizes if s in in_feed],
        }
    return chosen, notes, skipped


def save(cur, retailer_id: int, chosen: dict, day: dt.date) -> dict:
    counts = {"listings added": 0, "listings updated": 0, "prices added": 0, "prices updated": 0}
    for pid, item in chosen.items():
        # xmax = 0 only on rows this statement inserted, so it tells an insert from an update.
        cur.execute(
            """INSERT INTO listings (product_id, retailer_id, retailer_sku, url)
               VALUES (%s,%s,%s,%s)
               ON CONFLICT (product_id, retailer_id) DO UPDATE
               SET retailer_sku = EXCLUDED.retailer_sku, url = EXCLUDED.url, active = true
               RETURNING id, xmax = 0""",
            (pid, retailer_id, item["sku"], item["url"]),
        )
        listing_id, added = cur.fetchone()
        counts["listings added" if added else "listings updated"] += 1
        # The conflict can only be on this exact day, so past snapshots are never changed.
        cur.execute(
            """INSERT INTO price_snapshots (listing_id, captured_on, price, sizes_in_stock)
               VALUES (%s,%s,%s,%s)
               ON CONFLICT (listing_id, captured_on) DO UPDATE
               SET price = EXCLUDED.price, sizes_in_stock = EXCLUDED.sizes_in_stock
               RETURNING xmax = 0""",
            (listing_id, day, item["price"], item["sizes"]),
        )
        counts["prices added" if cur.fetchone()[0] else "prices updated"] += 1
    return counts


def import_feed(conn, retailer: str, path: str, dry_run: bool = False) -> None:
    rows = read_feed(path)
    day = dt.date.today()
    with conn.cursor() as cur:
        cur.execute("SELECT id FROM retailers WHERE name = %s", (retailer,))
        found = cur.fetchone()
        if found is None:
            raise FeedError(f"Unknown retailer: {retailer}. It must match a name in the retailers table.")
        chosen, notes, skipped = choose_rows(rows, load_products(cur))
        counts = save(cur, found[0], chosen, day)

    print(f"{retailer}, {day}: {len(rows)} rows read, {len(chosen)} products matched, {skipped} rows skipped")
    for note in notes:
        print(f"  {note}")
    if not chosen:
        raise FeedError("No usable rows, so nothing was saved.")
    print("  " + ", ".join(f"{n} {what}" for what, n in counts.items()))
    if dry_run:
        conn.rollback()
        print("  Dry run: nothing was saved.")


def main() -> int:
    ap = argparse.ArgumentParser(description="Import one retailer's product feed as today's prices.")
    ap.add_argument("feed", help="path to the CSV file")
    ap.add_argument("--retailer", required=True, help="retailer name, exactly as in the retailers table")
    ap.add_argument("--dry-run", action="store_true", help="report what would change, save nothing")
    args = ap.parse_args()
    sys.stdout.reconfigure(errors="replace")  # product names may not fit the Windows code page

    url = os.environ.get("DATABASE_URL", "postgresql://gearwatch:gearwatch@localhost:5432/gearwatch")
    try:
        # One transaction: commits on success, rolls back on any error.
        with psycopg.connect(url) as conn:
            import_feed(conn, args.retailer, args.feed, args.dry_run)
    except (FeedError, psycopg.Error) as e:
        print(f"Error: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
