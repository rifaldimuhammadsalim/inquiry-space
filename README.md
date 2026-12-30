# inquiry.space — Printable Kids' Ebooks Storefront & 6-Page Preview Reader

Static GitHub Pages storefront (pure HTML + CSS + vanilla JS, zero backend, zero server cost) for all **66 printable English kids' ebooks** under `inquiry.space`, connected directly to Payhip checkout (`https://payhip.com/inquiryspace` and per-book Payhip checkout URLs).

## Structure
- `index.html` — Bright catalog hub with live search, category & age filter pills, and all 66 books.
- `books/<slug>/index.html` — 66 dedicated SEO landing pages (unique `<title>`, Open Graph tags, animated benefit cards, interactive 6-page flip preview reader with Payhip lock screen, and related books cross-sell).
- `data/books.json` — Central manifest for all 66 ebooks (titles, ages, pages, USD prices, tailored benefit cards, and exact Payhip checkout URLs).
- `assets/covers/<slug>.webp` & `assets/previews/<slug>/page-1.webp` … `page-6.webp` — Compressed, watermarked (`inquiry.space — Preview`) preview assets only. **No full printable PDFs are stored in this repository.**
- `build_site.py` — Automation script that extracts 6 watermarked `.webp` previews from source/preview PDFs and regenerates `index.html`, all `books/<slug>/index.html`, `sitemap.xml`, and `robots.txt`.

## Rebuilding Locally
```bash
/Users/mac/lemo-opuscar/.venv/bin/python build_site.py           # full build (extracts missing WebP previews + all HTML)
/Users/mac/lemo-opuscar/.venv/bin/python build_site.py --skip-images  # fast HTML-only rebuild (<0.3s)
```

## Deploying to GitHub Pages
1. Initialize a Git repo inside `inquiry-space-store/` and push to GitHub (`main` branch).
2. In your GitHub repo **Settings → Pages**, set Source to **Deploy from a branch** → `main` / `/ (root)`.
3. Optionally point your custom domain `inquiry.space` via a `CNAME` file.
