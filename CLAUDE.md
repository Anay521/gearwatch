# Gearwatch

Price comparison and price-history site for outdoor gear (Camp & Hike, Climb, Run).
Shows the cheapest price across retailers, a 6-month price chart, a buy/wait verdict,
size-specific price alerts, and links to related REI Expert Advice articles.

## Current state

- **Prototype UI:** a single file, `web/index.html` (HTML + CSS + vanilla JS, no build step).
  It still generates its own sample data in the browser.
- **Database (done, roadmap step 2):** Postgres schema in `db/schema.sql`. `db/seed.py` loads
  the catalog from `data/*.json` plus 180 days of deterministic sample prices.
- **Feed importer (roadmap step 3, first half):** `ingest/import_feed.py` imports one retailer CSV per
  run. `data/sample_feeds/` holds fake feeds. Column names live in `COLUMNS` and are unverified
  against a real AvantLink feed.
- **All prices, stock and history are generated sample data** (seeded RNG in the script).
  Article links are real and verified.
- **Planned:** a real backend fed by affiliate product feeds (AvantLink first, then Amazon
  Associates). See "Roadmap".

## Tech stack

| Layer | Now | Planned |
|---|---|---|
| Frontend | Single `index.html`, vanilla JS, no framework | Same UI, reading from an API |
| Data | Postgres via `db/seed.py` (UI still uses in-browser `P` array) | Postgres, filled by feeds |
| Ingest | `ingest/import_feed.py`, run by hand on sample CSVs | Python daily job that downloads retailer datafeeds |
| API | none | Python (FastAPI) |
| Alerts | `localStorage` key `gw-alerts2` | DB table + email |
| Fonts | Geist (Google Fonts) | same |

## Commands

```bash
make setup && make db-up && make seed   # venv, Postgres in Docker, schema + sample data
make import-sample                      # sample feeds -> today's prices (run after seed)
make psql                               # SQL shell (DATABASE_URL from .env)
make seed-catalog                       # catalog only, no sample prices
make web                                # prototype at http://localhost:8000/#climb
node scripts/export_catalog.js web/index.html data   # re-export catalog JSON from the UI

# Syntax-check the inline script
python3 -c "import re;s=open('web/index.html').read();open('/tmp/s.js','w').write(re.findall(r'<script>\n(\{.*?\n\})\n</script>',s,re.S)[0])" && node --check /tmp/s.js

# Headless screenshot of a view
google-chrome --headless=new --window-size=1280,1500 --screenshot=shot.png "file://$PWD/web/index.html#p-0"
```

On Windows (PowerShell, no `make`), use `scripts/dev.ps1`. Keep it in step with the Makefile,
ASCII-only, and compatible with PowerShell 5.1.

```powershell
.\scripts\dev.ps1 setup    # .venv, dependencies, .env
.\scripts\dev.ps1 db-up    # Postgres in Docker; waits until it is ready
.\scripts\dev.ps1 seed     # schema + sample data (erases existing rows)
.\scripts\dev.ps1 import-sample   # sample feeds -> today's prices (run after seed)
.\scripts\dev.ps1 psql     # SQL shell in the Docker database
.\scripts\dev.ps1 web      # prototype at http://localhost:8000/#climb
```

## Routing (hash-based)

| Hash | View |
|---|---|
| `#` | Home: best deals across all categories |
| `#climb`, `#camp`, `#run` | Top-level category |
| `#climb--climbing-shoes` | Subcategory (`slug()` of the REI subcategory name) |
| `#p-<id>` | Product page |
| `#alerts` | Price alerts |

Hashes are ASCII letters, digits and hyphens only.

## Data model

The real schema is `db/schema.sql`: tables `retailers`, `categories`, `products`, `product_sizes`,
`listings`, `price_snapshots`, `articles`, `product_articles`, `alerts`, plus the views
`product_daily_low` (the chart series) and `product_stats` (the verdict). Price history = `price_snapshots`, one row per
listing per day. Never update past snapshots; insert new days only. Today's row may be updated by
a same-day re-import.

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
**Keep color to a minimum.**

### Tokens

```css
--bg:    light-dark(#fff,    #121212)
--ink:   light-dark(#1b1b1b, #ececec)   /* text, primary buttons, chart line */
--mute:  light-dark(#5f5f5f, #a3a3a3)   /* secondary text, brand names */
--line:  light-dark(#e3e3e3, #2c2c2c)   /* all borders and rules */
--soft:  light-dark(#f4f4f2, #1c1c1c)   /* image wells, hover fills, util bar */
--green: light-dark(#2d5a3d, #7fbf93)   /* logo accent, "good time to buy", 6-mo low marker */
--sale:  light-dark(#b3261e, #ff8a80)   /* sale prices ONLY */
```

- **Font:** Geist, weights 400/500/600/700. Headings 600 with letter-spacing −0.02em.
  Body text 16px; nothing smaller than 13px.
- **Radius:** inputs and buttons 8–10px, cards and image wells 12px, filter chips 999px.
- **Borders:** 1px `--line`. Shadows only on hover or overlays, and soft
  (e.g. `0 12px 24px -14px rgba(0,0,0,.25)`).
- **Icons:** line icons in a 48×48 viewBox, stroke 1.5, round joins (Hugeicons style),
  `currentColor`.
- **Motion:** 150–350ms, `cubic-bezier(.2,.8,.2,1)`. View fade-up, mega-menu drop,
  card lift on hover, chart line draws in. Everything is disabled under
  `prefers-reduced-motion`.
- **Header:** sticky with frosted backdrop (`backdrop-filter: blur(14px)`).
- **Do not add:** gradients beyond the subtle image-well radial, extra accent colors,
  emoji, decorative illustrations, colored left-border "callout" cards, pill badges for
  every status.

### Components

- **Product tile:** image well → brand (mute) → name → price (sale red if > 3% off) →
  "Compare at" → deal line.
- **Product page:** image | info column (price, verdict box, size chips, store table,
  alert form) → Price history (segmented 30/90/180-day control + chart + 4 facts + notes)
  → Related articles → More in subcategory.
- **Segmented control:** soft track; the active segment is white with a 1px shadow.

### Accessibility

- 44px minimum tap targets.
- Visible `:focus-visible` ring in `--green`.
- Tables stay readable at 360px wide (wrap them in `.scroll`).

## Motion libraries

When adding motion, pick a library deliberately and say exactly how the motion should behave
(trigger, duration, easing, distance). Don't just ask for "make it premium." Gearwatch is a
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
3. ~~Feed importer against a sample AvantLink-format CSV.~~ Done. Next: a daily cron job.
4. Product matching across retailers (brand + model + UPC/GTIN when present).
5. API endpoints: `/products`, `/products/:id`, `/products/:id/history`, `/alerts`.
6. Point the frontend at the API; remove the RNG data.
7. Alert emails after each import.
8. Apply to AvantLink once the site is live with guides and real traffic.
