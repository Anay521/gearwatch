# PriceCrux

The site was called Gearwatch until December 2026. The repo, database and Docker names and the `gw-` localStorage keys
keep the old name on purpose, so local setups and saved alerts still work.

Price comparison and price-history site for outdoor gear (Camp & Hike, Climb, Run).
Shows the cheapest price across retailers, a 6-month price chart, a buy/wait verdict,
size-specific price alerts, and links to related REI Expert Advice articles.

## Current state

- **Prototype UI:** `web/index.html` (HTML + CSS + vanilla JS, no build step) plus photos in `web/img/`.
  It still generates its own sample data in the browser.
- **Database (done, roadmap step 2):** Postgres schema in `db/schema.sql`. `db/seed.py` loads
  the catalog from `data/*.json` plus 180 days of deterministic sample prices.
- **All prices, stock and history are generated sample data** (seeded RNG in the script).
  Article links are real and verified.
- **Planned:** a real backend fed by affiliate product feeds (AvantLink first, then Amazon
  Associates). See "Roadmap".

## Tech stack

| Layer | Now | Planned |
|---|---|---|
| Frontend | Single `index.html`, vanilla JS, no framework | Same UI, reading from an API |
| Data | Postgres via `db/seed.py` (UI still uses in-browser `P` array) | Postgres, filled by feeds |
| Ingest | none | Python daily job that downloads retailer datafeeds |
| API | none | Python (FastAPI) |
| Alerts | `localStorage` key `gw-alerts2` | DB table + email |
| Fonts | Geist (Google Fonts) | same |

## Commands

```bash
make setup && make db-up && make seed   # venv, Postgres in Docker, schema + sample data
make psql                               # SQL shell (DATABASE_URL from .env)
make seed-catalog                       # catalog only, no sample prices
make web                                # prototype at http://localhost:8000/#climb
node scripts/export_catalog.js web/index.html data   # re-export catalog JSON from the UI

# Syntax-check the inline script
python3 -c "import re;s=open('web/index.html').read();open('/tmp/s.js','w').write(re.findall(r'<script>\n(\{.*?\n\})\n</script>',s,re.S)[0])" && node --check /tmp/s.js

# Headless screenshot of a view
google-chrome --headless=new --window-size=1280,1500 --screenshot=shot.png "file://$PWD/web/index.html#p-0"
```

## Routing (hash-based)

| Hash | View |
|---|---|
| `#` | Home: photo tiles, shop by gear, 8 biggest price drops |
| `#deals` | Price drops: every product, biggest discount first |
| `#climb`, `#camp`, `#run` | Top-level category |
| `#climb--climbing-shoes` | Subcategory (`slug()` of the REI subcategory name) |
| `#p-<id>` | Product page |
| `#alerts` | Price alerts |
| `#memberships` | Store memberships the shopper has |

Hashes are ASCII letters, digits and hyphens only.

## Data model

The real schema is `db/schema.sql`: tables `retailers`, `categories`, `products`, `product_sizes`,
`listings`, `price_snapshots`, `articles`, `product_articles`, `alerts`, plus the views
`product_daily_low` (the chart series) and `product_stats` (the verdict). Price history = `price_snapshots`, one row per
listing per day. Never update past snapshots; insert new days only.

Prototype `P` array fields map to it like this:

```
product:  id, n (name), b (brand), c (camp|climb|run), s (subcategory), l (leaf),
          m (list price/MSRP), sz (sizes[]), fw (footwear flag), roll (newer model out),
          i (icon key), a (article keys[]; "!" prefix = article features this product)
listing:  product_id, retailer, price, sizes_in_stock[]
price:    product_id, retailer, date, price          -- one row per day; builds history
alert:    product_id, size, target_price, (user/email)
```

Derived per product: `low[]` (cheapest across retailers per day), `now`, `min`, `avg`, `sig`.

**Verdict rule (`sig`):**
- `buy`: now ≤ 6-month min × 1.03
- `wait`: now > 6-month average × 1.01
- `fair`: everything else

## Memberships and marketplaces

- Memberships live in the `M` array in `web/index.html`; the shopper's picks are saved in
  `localStorage` key `gw-members`. Not in the database yet.
- Membership terms are real, not sample. Check the linked page before changing a rate or fee,
  and update the "checked" date on `#memberships`.
- Rewards are later store credit. Show them as "after rewards"; never fold them into `now`,
  `low[]`, the verdict or alerts.
- eBay has its own box on the product page (`p.ebay` new, `p.used` used). It is not in `p.shops`, so it never
  sets the lowest price, verdict or alerts. No used listings for harnesses, ropes, helmets or hardware.
  This split is prototype-only: `db/seed.py` still loads eBay as a normal store.
- `SKIP` leaves Amazon and Running Warehouse off the page. They are still in `data/retailers.json`.
- Store links (`URLS`) open store home pages until feeds supply product links.

## Categories

The category tree mirrors **REI's site menu** (checked Dec 2026). Keep names exactly as REI
writes them, apostrophes and ampersands included.

- **Camp & Hike:** Hiking, Backpacks, Tents, Sleeping Bags, Pads & Hammocks, Camp Kitchen,
  Camp Furniture, Hydration, Lighting, Electronics, Health & Safety, Gadgets & Gear
- **Climb:** Climbing Shoes, Climbing Harnesses, Climbing Ropes, Hardware, Essentials,
  Climbing Clothing, Mountaineering, Webbing & Cords
- **Run:** Men's Running Shoes, Men's Running Clothes, Women's Running Shoes,
  Women's Running Clothes, Running Packs, Fitness Electronics, Running Gear

Cycle and Water are out of scope.

## Related articles: rules

- Base URL: `https://www.rei.com/learn/expert-advice/<file>.html`, stored in the `A` map.
- **Only add a URL you have actually seen in a search result or on the live page.**
  Never guess a slug.
- Strip tracking query strings (`?cm_mmc=...`, `avad=...`).
- Mark an article with `!` only when it reviews or names that exact product.
- 2–3 articles per product: a buying guide, plus a tested/staff-picks review or a checklist.

## Design system

The style is clean retail, like REI and Backcountry, with shadcn-style components.
Bright and mostly white. Color comes from real outdoor photos and green controls.
This is the approved Gear shop design.
Light theme only.

### Tokens

```css
--bg:    #fff
--ink:   #14261b   /* text */
--mute:  #4d6155   /* secondary text, brand names */
--line:  #e2ebe4   /* all borders and rules */
--soft:  #f6fbf7   /* hover fills, segmented control */
--green: #117a3a   /* primary buttons, selected states, chart line; text on it is --bg */
--sale:  #d11f1f   /* sale prices ONLY */
--sun:   #ffc928                        /* 6-mo low marker */
--deep:  #0f4a26   /* top bar */
--mint:  #e6f6ea   /* good-time-to-buy box, chosen size */
--edge:  #6d8576   /* search box and size button borders */
```

- **Headings:** h1 and h2 use Archivo 800.
- **Font:** Geist, weights 400/500/600/700. Headings 600 with letter-spacing −0.02em.
  Body text 16px; nothing smaller than 13px.
- **Radius:** inputs and buttons 8–10px, cards and image wells 12px, filter chips 999px.
- **Borders:** 1px `--line`. Shadows only on hover or overlays, and soft
  (e.g. `0 12px 24px -14px rgba(0,0,0,.25)`).
- **Photos:** real photos, not drawings or icons. `web/img/p-<id>.jpg` per product and `web/img/<category>-<n>.jpg`
  for articles. Keep the "Example photo" label until a feed supplies the exact product's photo. Record every
  new photo in `web/img/SOURCES.md`.
- **Motion:** 150–350ms, `cubic-bezier(.2,.8,.2,1)`. View fade-up, mega-menu drop,
  card lift on hover, chart line draws in. Everything is disabled under
  `prefers-reduced-motion`.
- **Header:** sticky with frosted backdrop (`backdrop-filter: blur(14px)`). On phones it scrolls away.
- **Page headers:** `hero(category, crumb, title)` puts the title on white with a photo beside it (`HERO` maps
  category to photo). Product pages have none, so the price stays high on the page.
- **Do not add:** gradients, accent colors beyond the tokens, emoji, drawn illustrations, colored left-border "callout" cards, pill badges for
  every status.

### Components

- **Product tile:** photo → brand → name → price (sale red, old price and % off if > 3% off) → lowest store and
  store count → verdict line.
- **Home gear tiles:** `GEAR` lists subcategories, each with a photo at `web/img/gear-<slug>.jpg`.
- **Product page:** photo | info column (price, verdict box, size buttons, store button, alert button) → Compare
  stores (table with a Visit button per row, then the eBay box) → Price alert → Six-month price history
  (segmented 30/90/180-day control, chart from zero, 4 facts, notes) → Related articles → More in subcategory.
  The big price, discount, store and verdict follow the chosen size.
- **Segmented control:** soft track; the active segment is white with a 1px shadow.

### Accessibility

- 44px minimum tap targets.
- Visible `:focus-visible` ring in `--green`.
- Tables stay readable at 360px wide (wrap them in `.scroll`).

## Motion libraries

When adding motion, pick a library deliberately and say exactly how the motion should behave
(trigger, duration, easing, distance). Don't just ask for "make it premium." PriceCrux is a
shopping tool, so motion should help people scan and compare, never slow them down.

**Use**
- **Lenis** (darkroomengineering/lenis): smooth scrolling on long category and product pages.
  Keep `lerp` around 0.1, and turn it off under reduced motion.
- **Popmotion** or springs in general: size-chip press, segmented-control slider and alert
  "set" confirmation. Springs, not bounces.
- **ScrollReveal**, or a plain `IntersectionObserver`: fade up product tiles and article cards
  once, 8px, 300ms. Never re-animate on scroll-up.
- **dotLottie Web:** at most one small empty-state or "alert set" animation.

**Maybe later** (marketing or landing page only, never on browse or product pages)
- Theatre.js, Locomotive Scroll, Rive.

**Avoid** (wrong fit for a retail price tool; heavy, or noisy)
- mo.js bursts, PixiJS particles, React Three Fiber / Drei 3D scenes, VFX-JS glitch/bloom,
  Motion Canvas. These are fine for a hero section or demo video, not for comparing prices.

**Rules for all of them**
- Load from cdnjs or jsdelivr, with the version pinned.
- Respect `prefers-reduced-motion`.
- No animation may delay showing a price.

## Conventions

- Vanilla JS. Render with template strings plus `map().join('')`. Delegate events on `#view`.
- Escape any user-entered text before inserting it into HTML (`esc()`).
- Keep the whole script in one `{ }` block at the end of `<body>`.
- Don't use `localStorage` for anything but per-browser conveniences.
  Wrap every call in try/catch.
- Every sample-data surface must stay labeled as sample until real feeds are connected.
- **Don't scrape retailer sites.** Data comes from affiliate feeds or APIs only.

## Workflow

1. Use **Plan Mode** first for any change bigger than a small tweak, and review the plan
   before code is written.
2. Build **one feature at a time** and get it working end to end before starting the next.
3. After each feature, run the syntax check and a headless screenshot of the affected views.
4. **Review `git diff`** before every commit. Use small commits with clear messages.
5. Update this file whenever the stack, tokens or conventions change.

## Roadmap

1. ~~Repo setup: `web/`, git, this file.~~ Done
2. ~~Postgres schema + seed from prototype data.~~ Done
3. Feed importer against a sample AvantLink-format CSV, then a daily cron job.
4. Product matching across retailers (brand + model + UPC/GTIN when present).
5. API endpoints: `/products`, `/products/:id`, `/products/:id/history`, `/alerts`.
6. Point the frontend at the API; remove the RNG data.
7. Alert emails after each import.
8. Apply to AvantLink once the site is live with guides and real traffic.
