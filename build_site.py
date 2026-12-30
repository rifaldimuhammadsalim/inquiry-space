#!/usr/bin/env python3
"""
inquiry.space — Static GitHub Pages Storefront & 6-Page Preview Builder
Reads data/books.json, extracts pages 1-6 from preview PDFs (or 6 non-blank
interior sample pages) into watermarked compressed .webp previews, compresses
covers to .webp, and builds:
  - index.html (main catalog hub for all 66 books)
  - books/<slug>/index.html (dedicated SEO landing page per book)
  - sitemap.xml & robots.txt

NEVER copies full printable PDFs into the public GitHub Pages directory.
"""
import argparse
import html
import json
import math
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parent
DATA_FILE = ROOT / "data" / "books.json"
ASSETS_COVERS = ROOT / "assets" / "covers"
ASSETS_PREVIEWS = ROOT / "assets" / "previews"
BOOKS_DIR = ROOT / "books"
TOOLS_DIR = ROOT / "tools"

GOOGLE_FONTS = (
    '<link rel="preconnect" href="https://fonts.googleapis.com">\n'
    '  <link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>\n'
    '  <link href="https://fonts.googleapis.com/css2?family=Fredoka:wght@500;600;700&family=Nunito:wght@500;600;700;800&display=swap" rel="stylesheet">'
)


def esc(s: str) -> str:
    return html.escape(str(s or ""), quote=True)


def ensure_pdf_renderer() -> Path:
    bin_path = TOOLS_DIR / "render_6pages"
    src_path = TOOLS_DIR / "render_6pages.m"
    if bin_path.exists():
        return bin_path
    if sys.platform == "darwin" and src_path.exists():
        print("Compiling native macOS PDFKit 6-page preview renderer...")
        subprocess.check_call([
            "clang", "-O2", "-fobjc-arc",
            "-framework", "Foundation", "-framework", "PDFKit", "-framework", "AppKit",
            str(src_path), "-o", str(bin_path),
        ])
        return bin_path
    raise RuntimeError("Native PDFKit renderer requires macOS clang (or install pdftoppm).")


def load_watermark_font(size: int):
    candidates = [
        "/System/Library/Fonts/Supplemental/Arial Rounded Bold.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/System/Library/Fonts/Helvetica.ttc",
    ]
    for c in candidates:
        if os.path.exists(c):
            try:
                return ImageFont.truetype(c, size)
            except Exception:
                pass
    return ImageFont.load_default()


def watermark_and_save_webp(src_png: Path, dst_webp: Path, max_width: int = 900, quality: int = 80):
    img = Image.open(src_png).convert("RGBA")
    if img.width > max_width:
        ratio = max_width / float(img.width)
        img = img.resize((max_width, int(round(img.height * ratio))), Image.Resampling.LANCZOS)

    w, h = img.size
    overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))

    # Subtle diagonal "inquiry.space — Preview" watermark
    wm_layer = Image.new("RGBA", (w * 2, h * 2), (0, 0, 0, 0))
    wm_draw = ImageDraw.Draw(wm_layer)
    font_diag = load_watermark_font(max(26, w // 24))
    text = "inquiry.space  •  Preview"
    bbox = wm_draw.textbbox((0, 0), text, font=font_diag)
    tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
    step_x = max(tw + 140, 380)
    step_y = max(th + 170, 260)
    for y in range(0, h * 2, step_y):
        offset = (step_x // 2) if ((y // step_y) % 2 == 1) else 0
        for x in range(-step_x, w * 2, step_x):
            wm_draw.text((x + offset, y), text, font=font_diag, fill=(30, 58, 95, 28))
    wm_rot = wm_layer.rotate(28, resample=Image.Resampling.BICUBIC, expand=False)
    cx, cy = wm_rot.width // 2, wm_rot.height // 2
    cropped = wm_rot.crop((cx - w // 2, cy - h // 2, cx - w // 2 + w, cy - h // 2 + h))
    overlay = Image.alpha_composite(overlay, cropped)

    # Subtle friendly pastel bottom strip
    bar_h = max(28, h // 32)
    bar_draw = ImageDraw.Draw(overlay)
    bar_draw.rectangle([(0, h - bar_h), (w, h)], fill=(239, 249, 255, 215))
    font_bar = load_watermark_font(max(13, bar_h - 12))
    bar_txt = "inquiry.space — Free 6-Page Preview  •  Full High-Res Printable PDF on Payhip"
    bb = bar_draw.textbbox((0, 0), bar_txt, font=font_bar)
    bx = (w - (bb[2] - bb[0])) // 2
    by = h - bar_h + (bar_h - (bb[3] - bb[1])) // 2 - 2
    bar_draw.text((bx, by), bar_txt, font=font_bar, fill=(30, 58, 95, 195))

    final = Image.alpha_composite(img, overlay).convert("RGB")
    dst_webp.parent.mkdir(parents=True, exist_ok=True)
    final.save(dst_webp, "WEBP", quality=quality, method=4)


def compress_cover_webp(src_img: Path, dst_webp: Path, max_height: int = 720, quality: int = 84):
    img = Image.open(src_img).convert("RGB")
    if img.height > max_height:
        ratio = max_height / float(img.height)
        img = img.resize((int(round(img.width * ratio)), max_height), Image.Resampling.LANCZOS)
    dst_webp.parent.mkdir(parents=True, exist_ok=True)
    img.save(dst_webp, "WEBP", quality=quality, method=4)


def build_images(books: list, force: bool = False):
    ASSETS_COVERS.mkdir(parents=True, exist_ok=True)
    ASSETS_PREVIEWS.mkdir(parents=True, exist_ok=True)

    render_bin = ensure_pdf_renderer()
    jobs = []
    tmp_dirs = {}

    with tempfile.TemporaryDirectory(prefix="inquiry_previews_") as tmp_root:
        tmp_root_p = Path(tmp_root)
        for bk in books:
            slug = bk["slug"]
            src = bk.get("buildSources", {})

            # 1. Cover .webp
            dst_cover = ROOT / bk["coverImage"]
            src_cover = Path(src.get("sourceCover") or "")
            if (force or not dst_cover.exists()) and src_cover.exists():
                compress_cover_webp(src_cover, dst_cover)

            # 2. 6-page preview .webp check
            out_dir = ASSETS_PREVIEWS / slug
            existing = [out_dir / f"page-{i}.webp" for i in range(1, 7)]
            if not force and all(p.exists() and p.stat().st_size > 1000 for p in existing):
                continue

            preview_pdf = Path(src.get("previewPdf") or "") if src.get("previewPdf") else None
            source_pdf = Path(src.get("sourcePdf") or "") if src.get("sourcePdf") else None

            book_tmp = tmp_root_p / slug
            book_tmp.mkdir(parents=True, exist_ok=True)
            tmp_dirs[slug] = book_tmp

            if preview_pdf and preview_pdf.exists():
                jobs.append(f"exact\t{preview_pdf}\t{book_tmp}\t6\t1.35")
            elif source_pdf and source_pdf.exists():
                jobs.append(f"smart\t{source_pdf}\t{book_tmp}\t6\t1.30")
            else:
                print(f"WARNING: No PDF source found for {slug}")

        if jobs:
            tsv = tmp_root_p / "jobs.tsv"
            tsv.write_text("\n".join(jobs) + "\n", encoding="utf-8")
            print(f"Extracting 6-page previews for {len(jobs)} books...")
            subprocess.check_call([str(render_bin), "--batch", str(tsv)])

            done = 0
            for slug, book_tmp in tmp_dirs.items():
                out_dir = ASSETS_PREVIEWS / slug
                out_dir.mkdir(parents=True, exist_ok=True)
                for i in range(1, 7):
                    src_png = book_tmp / f"page-{i}.png"
                    if src_png.exists():
                        watermark_and_save_webp(src_png, out_dir / f"page-{i}.webp")
                done += 1
                if done % 15 == 0 or done == len(tmp_dirs):
                    print(f"Watermarked & encoded WebP previews: {done}/{len(tmp_dirs)} books")
        else:
            print("All 66 books' WebP covers & 6-page previews are already up to date.")


def animated_benefit_svg(anim_type: str, card_idx: int) -> str:
    """Category-specific animated, eye-free playful micro-icons."""
    if anim_type == "scissor" and card_idx == 0:
        return (
            '<svg class="anim-scissor" width="38" height="38" viewBox="0 0 48 48" fill="none" aria-hidden="true">'
            '<g class="blade-top"><path d="M18 24 L41 13 C42 15 40 18 37 19 L18 26 Z" fill="#38BDF8"/></g>'
            '<g class="blade-bot"><path d="M18 24 L41 35 C42 33 40 30 37 29 L18 22 Z" fill="#FB7185"/></g>'
            '<circle cx="13" cy="17" r="6" stroke="#FB7185" stroke-width="3.5" fill="#FFF1F2"/>'
            '<circle cx="13" cy="31" r="6" stroke="#38BDF8" stroke-width="3.5" fill="#EFF9FF"/>'
            '<circle cx="21" cy="24" r="2.5" fill="#FACC15"/>'
            '</svg>'
        )
    if anim_type == "math" and card_idx == 0:
        return (
            '<svg class="anim-math" width="38" height="38" viewBox="0 0 48 48" fill="none" aria-hidden="true">'
            '<g class="tile-a"><rect x="4" y="10" width="18" height="18" rx="6" fill="#38BDF8"/><path d="M13 14v10M8 19h10" stroke="#FFF" stroke-width="3" stroke-linecap="round"/></g>'
            '<g class="tile-b"><rect x="26" y="20" width="18" height="18" rx="6" fill="#34D399"/><path d="M30 27h10M30 32h10" stroke="#FFF" stroke-width="3" stroke-linecap="round"/></g>'
            '</svg>'
        )
    if anim_type == "readiness" and card_idx == 0:
        return (
            '<svg class="anim-readiness" width="38" height="38" viewBox="0 0 48 48" fill="none" aria-hidden="true">'
            '<rect x="6" y="6" width="36" height="36" rx="10" fill="#FEFCE8" stroke="#FACC15" stroke-width="3"/>'
            '<path class="star-chk" d="M24 12l3.1 6.3 7 1-5.1 4.9 1.2 7-6.2-3.3-6.2 3.3 1.2-7-5.1-4.9 7-1L24 12z" fill="#FACC15"/>'
            '</svg>'
        )
    if anim_type == "coding" and card_idx == 0:
        return (
            '<svg class="anim-coding" width="38" height="38" viewBox="0 0 48 48" fill="none" aria-hidden="true">'
            '<rect class="step-1" x="4" y="16" width="11" height="16" rx="4" fill="#38BDF8"/>'
            '<rect class="step-2" x="18" y="16" width="11" height="16" rx="4" fill="#A78BFA"/>'
            '<rect class="step-3" x="32" y="16" width="12" height="16" rx="4" fill="#34D399"/>'
            '<path d="M8 24h3M22 24h3M36 24h4" stroke="#FFF" stroke-width="3" stroke-linecap="round"/>'
            '</svg>'
        )
    if anim_type == "story" and card_idx == 0:
        return (
            '<svg class="anim-story" width="38" height="38" viewBox="0 0 48 48" fill="none" aria-hidden="true">'
            '<path d="M6 14 C14 11 21 13 24 17 L24 38 C20 34 13 33 6 35 Z" fill="#38BDF8"/>'
            '<path class="page-wave" d="M42 14 C34 11 27 13 24 17 L24 38 C28 34 35 33 42 35 Z" fill="#34D399"/>'
            '<circle cx="24" cy="10" r="4" fill="#FACC15"/>'
            '</svg>'
        )
    if anim_type == "coloring" and card_idx == 0:
        return (
            '<svg class="anim-coloring" width="38" height="38" viewBox="0 0 48 48" fill="none" aria-hidden="true">'
            '<g class="crayon-body">'
            '<path d="M12 34 L30 10 L38 16 L20 40 L10 42 Z" fill="#FB7185"/>'
            '<path d="M26 15 L34 21" stroke="#FACC15" stroke-width="4"/>'
            '<path d="M18 26 L26 32" stroke="#FACC15" stroke-width="4"/>'
            '</g></svg>'
        )
    if anim_type == "travel" and card_idx == 0:
        return (
            '<svg class="anim-travel" width="38" height="38" viewBox="0 0 48 48" fill="none" aria-hidden="true">'
            '<g class="die-box">'
            '<rect x="9" y="9" width="30" height="30" rx="8" fill="#FACC15" stroke="#FB923C" stroke-width="3"/>'
            '<circle cx="18" cy="18" r="2.8" fill="#1E3A5F"/>'
            '<circle cx="30" cy="18" r="2.8" fill="#1E3A5F"/>'
            '<circle cx="24" cy="24" r="2.8" fill="#1E3A5F"/>'
            '<circle cx="18" cy="30" r="2.8" fill="#1E3A5F"/>'
            '<circle cx="30" cy="30" r="2.8" fill="#1E3A5F"/>'
            '</g></svg>'
        )

    # Secondary cards reuse copied eye-free zero-stroke SVGs from assets/svgs/
    svg_cycle = ["star.svg", "crayon.svg", "pencil.svg", "rainbow.svg"]
    chosen = svg_cycle[card_idx % len(svg_cycle)]
    return f'<img src="../../assets/svgs/{chosen}" alt="" width="34" height="34" loading="lazy" aria-hidden="true">'


def format_price(p: str) -> str:
    return "$" + p[:-3] if p.endswith(".00") else "$" + p


def pick_related(book: dict, all_books: list, limit: int = 4) -> list:
    same_cat = [b for b in all_books if b["slug"] != book["slug"] and b["category"] == book["category"]]
    others = [b for b in all_books if b["slug"] != book["slug"] and b["category"] != book["category"]]
    # Rotate deterministically by book id so cross-sell links vary across all 66 pages
    offset = (book["id"] * 3) % max(1, len(same_cat))
    rotated = same_cat[offset:] + same_cat[:offset]
    picks = rotated[:limit]
    if len(picks) < limit:
        picks += others[: limit - len(picks)]
    return picks[:limit]


def render_book_card(b: dict, prefix: str) -> str:
    book_href = f"{prefix}books/{b['slug']}/index.html"
    cover_src = f"{prefix}{b['coverImage']}"
    price_disp = format_price(b["priceUsd"])
    featured_cls = " featured-card" if b.get("featured") else ""
    ribbon = '<span class="featured-ribbon">Popular Pick</span>' if b.get("featured") else ""
    tags_attr = esc("|".join(b.get("tags", [b["category"]])))
    search_attr = esc(f"{b['title']} {b['fullTitle']} {b['category']} {b['ageRange']} {b['tagline']}")

    return f"""
      <article class="book-card{featured_cls}" data-tags="{tags_attr}" data-age="{esc(b['ageBucket'])}" data-search="{search_attr}">
        {ribbon}
        <a href="{book_href}" class="card-cover-wrap {esc(b['tint'])}" aria-label="Preview {esc(b['title'])}">
          <img src="{cover_src}" alt="{esc(b['title'])} cover" loading="lazy" width="320" height="414">
        </a>
        <div class="card-meta-pills">
          <span class="mini-pill">{esc(b['ageRange'])}</span>
          <span class="mini-pill pages">{b['pages']} Pages</span>
          <span class="mini-pill price">{price_disp}</span>
        </div>
        <h3 class="card-title"><a href="{book_href}">{esc(b['title'])}</a></h3>
        <p class="card-desc">{esc(b['tagline'])}</p>
        <div class="card-actions">
          <a href="{book_href}#preview-reader" class="btn btn-sky btn-sm">6-Page Preview</a>
          <a href="{esc(b['payhipUrl'])}" class="btn btn-payhip btn-sm" target="_blank" rel="noopener">Buy {price_disp}</a>
        </div>
      </article>"""


def render_book_page(b: dict, all_books: list, site: dict) -> str:
    payhip_url = b.get("payhipUrl") or site["defaultPayhipStore"]
    price_disp = format_price(b["priceUsd"])
    canonical = f"{site['siteUrl']}/books/{b['slug']}/"
    og_image = f"{site['siteUrl']}/{b['coverImage']}"
    meta_desc = f"{b['tagline']} ({b['pages']} pages, {b['ageRange']}, 100% English printable PDF — only {price_disp} on Payhip. Try the free 6-page preview!)"

    preview_paths = [f"../../{p}" for p in b["previewPages"]]
    pages_json = esc(json.dumps(preview_paths))

    benefit_cards_html = []
    for idx, ben in enumerate(b["benefits"][:4]):
        icon_html = animated_benefit_svg(b["animationType"], idx)
        benefit_cards_html.append(f"""
          <div class="benefit-card">
            <div class="benefit-icon-box">{icon_html}</div>
            <h3>{esc(ben['title'])}</h3>
            <p>{esc(ben['text'])}</p>
          </div>""")

    related_html = "".join(render_book_card(r, "../../") for r in pick_related(b, all_books, 4))

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>{esc(b['title'])} ({b['pages']} Pages) | inquiry.space Printable Kids' Ebooks</title>
  <meta name="description" content="{esc(meta_desc)}">
  <link rel="canonical" href="{esc(canonical)}">
  <meta property="og:type" content="product">
  <meta property="og:site_name" content="inquiry.space">
  <meta property="og:title" content="{esc(b['title'])} — Free 6-Page Preview &amp; Printable PDF">
  <meta property="og:description" content="{esc(meta_desc)}">
  <meta property="og:url" content="{esc(canonical)}">
  <meta property="og:image" content="{esc(og_image)}">
  <meta name="twitter:card" content="summary_large_image">
  <meta name="twitter:title" content="{esc(b['title'])} ({b['pages']} Pages)">
  <meta name="twitter:description" content="{esc(meta_desc)}">
  <meta name="twitter:image" content="{esc(og_image)}">
  <link rel="icon" type="image/png" href="../../assets/brand/favicon.png">
  <link rel="apple-touch-icon" href="../../assets/brand/apple-touch-icon.png">
  {GOOGLE_FONTS}
  <link rel="stylesheet" href="../../assets/css/style.css?v=2">
</head>
<body>
  <header class="site-header">
    <div class="container nav-inner">
      <a href="../../index.html" class="brand-logo">
        <span class="brand-badge"><img src="../../assets/brand/logo.webp" alt="inquiry.space logo" width="44" height="44"></span>
        <span>inquiry.space</span>
      </a>
      <nav class="nav-links" aria-label="Primary">
        <a href="../../index.html" class="nav-link">All 66 Books</a>
        <a href="#preview-reader" class="nav-link">Free Preview</a>
        <a href="{esc(payhip_url)}" class="btn btn-payhip btn-sm" target="_blank" rel="noopener">Buy PDF · {price_disp}</a>
      </nav>
    </div>
  </header>

  <main>
    <!-- Bright Hero Section -->
    <section class="book-hero">
      <img src="../../assets/svgs/cloud.svg" alt="" class="hero-deco float-slow" style="top:18px;left:3%;width:84px;" aria-hidden="true">
      <img src="../../assets/svgs/star.svg" alt="" class="hero-deco float-med" style="top:34px;right:6%;width:52px;" aria-hidden="true">
      <img src="../../assets/svgs/pencil.svg" alt="" class="hero-deco float-sway" style="bottom:20px;right:4%;width:58px;" aria-hidden="true">

      <div class="container">
        <nav class="breadcrumb" aria-label="Breadcrumb">
          <a href="../../index.html">Home</a>
          <span>/</span>
          <a href="../../index.html#catalog-grid">{esc(b['category'])}</a>
          <span>/</span>
          <span>{esc(b['title'])}</span>
        </nav>

        <div class="book-hero-grid" style="margin-top:16px;">
          <div class="cover-stage">
            <span class="sparkle-badge top-left">{esc(b['ageRange'])}</span>
            <span class="sparkle-badge top-right">Instant PDF</span>
            <span class="sparkle-badge bot-right">Print at Home</span>
            <div class="cover-3d">
              <img src="../../{esc(b['coverImage'])}" alt="{esc(b['fullTitle'])} front cover" width="320" height="414">
            </div>
          </div>

          <div>
            <div class="hero-badges">
              <span class="hero-pill">{esc(b['category'])}</span>
              <span class="hero-pill mint">{b['pages']} High-Res Pages</span>
              <span class="hero-pill sun">{esc(b['colorMode'])}</span>
              <span class="hero-pill coral">{esc(b['language'])}</span>
            </div>
            <h1>{esc(b['fullTitle'])}</h1>
            <p class="book-tagline">{esc(b['tagline'])}</p>

            <div class="price-callout">
              <span class="price-amount">{price_disp}</span>
              <span class="price-note">One-time purchase · Print unlimited family copies</span>
            </div>

            <div class="hero-cta-row">
              <a href="#preview-reader" class="btn btn-sunny btn-lg">Try 6-Page Free Preview</a>
              <a href="{esc(payhip_url)}" class="btn btn-payhip btn-lg" target="_blank" rel="noopener">Buy on Payhip ({price_disp})</a>
            </div>
          </div>
        </div>
      </div>
    </section>

    <!-- Scroll-Reveal Benefit Cards -->
    <section class="section-block tinted-cream">
      <div class="container">
        <div class="section-header">
          <h2>Why Kids &amp; Parents Love This Book</h2>
          <p>Thoughtfully designed by {esc(site['author'])} &amp; illustrated by {esc(site['illustrator'])} for joyful, screen-free learning.</p>
        </div>
        <div class="benefits-grid">
          {''.join(benefit_cards_html)}
        </div>
      </div>
    </section>

    <!-- Interactive 6-Page Preview Reader + Payhip Lock -->
    <section class="section-block tinted-sky" id="preview-section">
      <div class="container">
        <div class="section-header">
          <h2>Peek Inside — Interactive 6-Page Free Preview</h2>
          <p>Flip through 6 real sample pages right here before downloading the complete {b['pages']}-page printable PDF.</p>
        </div>

        <div class="reader-shell" id="preview-reader" data-pages="{pages_json}">
          <div class="reader-topbar">
            <span class="reader-badge">Free Sample Reader · {esc(b['title'])}</span>
            <span class="reader-counter" id="reader-counter">1 / 6</span>
          </div>

          <div class="reader-viewport">
            <img id="reader-img" class="reader-page-img" src="{esc(preview_paths[0])}" alt="Preview page 1 of 6" width="800" height="1035">

            <!-- Friendly Bright Lock Overlay after Page 6 -->
            <div class="lock-overlay" id="lock-overlay" aria-hidden="true">
              <div class="lock-card">
                <div class="lock-icon-circle" aria-hidden="true">✨</div>
                <h3>You reached the end of the free preview!</h3>
                <p>Unlock the complete high-resolution printable PDF ({b['pages']} pages) and print as many copies as you like at home.</p>
                <div class="lock-actions">
                  <a href="{esc(payhip_url)}" class="btn btn-payhip btn-lg" target="_blank" rel="noopener">Buy &amp; Download Full PDF on Payhip ({price_disp})</a>
                  <button type="button" id="lock-back-btn" class="btn btn-sky btn-sm">Back to Page 1</button>
                </div>
              </div>
            </div>
          </div>

          <div class="reader-controls">
            <button type="button" id="reader-prev" class="btn btn-sky btn-sm">← Previous</button>
            <div class="progress-dots" id="reader-dots" aria-label="Preview page progress"></div>
            <button type="button" id="reader-next" class="btn btn-sunny btn-sm">Next Page →</button>
          </div>
        </div>
      </div>
    </section>

    <!-- Bright Parent Reassurance Strip -->
    <section class="reassurance-strip" aria-label="Parent reassurance">
      <div class="container reassurance-grid">
        <div class="reassurance-item">⚡ Instant Download</div>
        <div class="reassurance-item">🖨️ Print Unlimited Copies</div>
        <div class="reassurance-item">🌈 Kid-Safe &amp; Ad-Free</div>
        <div class="reassurance-item">🇬🇧 100% English Printable PDF</div>
      </div>
    </section>

    <!-- Cross-Sell Grid -->
    <section class="section-block tinted-cream">
      <div class="container">
        <div class="section-header">
          <h2>More Fun Printable Books</h2>
          <p>Explore more screen-free English activity books, math adventures, and storybooks from inquiry.space!</p>
        </div>
        <div class="books-grid">
          {related_html}
        </div>
        <div style="text-align:center;">
          <a href="../../index.html" class="btn btn-sky btn-lg">Browse All 66 Printable Books →</a>
        </div>
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <div class="container footer-inner">
      <div>
        <a href="../../index.html" class="brand-logo">
          <span class="brand-badge"><img src="../../assets/brand/logo.webp" alt="inquiry.space logo" width="44" height="44"></span>
          <span>inquiry.space</span>
        </a>
        <p class="footer-copy">Bright, screen-free printable English books for curious kids · Instant PDF checkout via Payhip.</p>
      </div>
      <div class="nav-links">
        <a href="../../index.html" class="btn btn-sky btn-sm">Full 66-Book Catalog</a>
        <a href="{esc(site['defaultPayhipStore'])}" class="btn btn-payhip btn-sm" target="_blank" rel="noopener">Visit Payhip Store</a>
      </div>
    </div>
  </footer>

  <script src="../../assets/js/reader.js" defer></script>
</body>
</html>
"""


def render_index_page(manifest: dict) -> str:
    site = manifest["site"]
    books = manifest["books"]
    categories = manifest["categories"]
    age_buckets = manifest["ageBuckets"]

    cat_pills = "\n".join(
        f'<button type="button" class="filter-pill{" active" if c == "All" else ""}" data-cat-filter="{esc(c)}">{esc(c)}</button>'
        for c in categories
    )
    age_pills = "\n".join(
        f'<button type="button" class="age-pill{" active" if a["id"] == "all" else ""}" data-age-filter="{esc(a["id"])}">{esc(a["label"])}</button>'
        for a in age_buckets
    )
    cards_html = "".join(render_book_card(b, "") for b in books)

    return f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8">
  <meta name="viewport" content="width=device-width, initial-scale=1.0">
  <title>inquiry.space — 66 Printable Kids' Activity Books, Workbooks &amp; Storybooks</title>
  <meta name="description" content="Explore 66 joyful, screen-free English printable kids' activity books, math workbooks, scissor skills, coding puzzles, and science storybooks. Try free 6-page previews &amp; download instantly on Payhip ($1–$6).">
  <link rel="canonical" href="{esc(site['siteUrl'])}/">
  <meta property="og:type" content="website">
  <meta property="og:site_name" content="inquiry.space">
  <meta property="og:title" content="inquiry.space — 66 Printable Kids' Activity Books &amp; Free 6-Page Previews">
  <meta property="og:description" content="Bright, screen-free English printable ebooks for kids ages 3–12. Flip through free 6-page previews and download full high-res PDFs on Payhip ($1–$6).">
  <meta property="og:url" content="{esc(site['siteUrl'])}/">
  <meta property="og:image" content="{esc(site['siteUrl'])}/{esc(books[0]['coverImage'])}">
  <link rel="icon" type="image/png" href="assets/brand/favicon.png">
  <link rel="apple-touch-icon" href="assets/brand/apple-touch-icon.png">
  {GOOGLE_FONTS}
  <link rel="stylesheet" href="assets/css/style.css?v=2">
</head>
<body>
  <header class="site-header">
    <div class="container nav-inner">
      <a href="index.html" class="brand-logo">
        <span class="brand-badge"><img src="assets/brand/logo.webp" alt="inquiry.space logo" width="44" height="44"></span>
        <span>inquiry.space</span>
      </a>
      <nav class="nav-links" aria-label="Primary">
        <a href="#catalog" class="nav-link">Browse 66 Books</a>
        <a href="{esc(site['defaultPayhipStore'])}" class="btn btn-payhip btn-sm" target="_blank" rel="noopener">Shop on Payhip</a>
      </nav>
    </div>
  </header>

  <main>
    <!-- Cheerful Pastel Hero Banner -->
    <section class="catalog-hero">
      <img src="assets/svgs/sun.svg" alt="" class="hero-deco float-slow" style="top:20px;left:4%;width:82px;" aria-hidden="true">
      <img src="assets/svgs/cloud.svg" alt="" class="hero-deco float-med" style="top:32px;right:5%;width:96px;" aria-hidden="true">
      <img src="assets/svgs/pencil.svg" alt="" class="hero-deco float-sway" style="bottom:24px;left:6%;width:64px;" aria-hidden="true">
      <img src="assets/svgs/rainbow.svg" alt="" class="hero-deco float-slow" style="bottom:18px;right:6%;width:96px;" aria-hidden="true">

      <div class="container catalog-hero-inner">
        <div class="eyebrow-pill">
          <img src="assets/svgs/star.svg" alt="" width="20" height="20" aria-hidden="true">
          <span>66 Screen-Free English Printable Books · Ages 3–12</span>
        </div>
        <h1>
          Joyful Printable <span class="hl-sky">Activity Books</span> &amp; <span class="hl-coral">Kids' Workbooks</span>
        </h1>
        <p class="lead">
          Peek inside every single book with our interactive <strong>6-page free preview reader</strong>, then unlock the full high-resolution printable PDF on Payhip for just <strong>$1 to $6</strong>!
        </p>
        <div class="hero-cta-row" style="justify-content:center;">
          <a href="#catalog" class="btn btn-sunny btn-lg">Explore All 66 Books</a>
          <a href="{esc(site['defaultPayhipStore'])}" class="btn btn-payhip btn-lg" target="_blank" rel="noopener">Visit Payhip Store</a>
        </div>
        <div class="hero-stats">
          <span class="stat-chip">📚 66 Unique English Books</span>
          <span class="stat-chip mint">👀 Free 6-Page Preview Every Book</span>
          <span class="stat-chip sun">💛 Affordable $1–$6 PDFs</span>
          <span class="stat-chip coral">🖨️ Print Unlimited Family Copies</span>
        </div>
      </div>
    </section>

    <!-- Live Search & Colorful Category / Age Filters -->
    <section class="filter-section" id="catalog">
      <div class="container">
        <div class="search-bar-wrap">
          <span aria-hidden="true">🔍</span>
          <input type="search" id="catalog-search" class="search-input" placeholder="Search math, scissor skills, coding, storybooks, coloring, ages..." aria-label="Search printable books">
          <button type="button" id="search-clear" class="search-clear">Clear</button>
        </div>

        <div class="pills-row" role="group" aria-label="Filter by category">
          {cat_pills}
        </div>
        <div class="pills-row" role="group" aria-label="Filter by age">
          {age_pills}
        </div>

        <div class="catalog-count-bar">
          <div class="catalog-count-text" id="catalog-count">Showing all {len(books)} printable kids' ebooks</div>
          <a href="{esc(site['defaultPayhipStore'])}" class="nav-link" target="_blank" rel="noopener">Direct Payhip Storefront →</a>
        </div>

        <div class="books-grid" id="catalog-grid">
          {cards_html}
        </div>

        <div class="empty-state" id="catalog-empty">
          <h3>No matching books found!</h3>
          <p>Try a different keyword or reset the filters to explore all {len(books)} fun printable ebooks.</p>
          <button type="button" id="reset-filters" class="btn btn-sunny">Show All {len(books)} Books</button>
        </div>
      </div>
    </section>

    <!-- Bright Parent Reassurance Strip -->
    <section class="reassurance-strip" aria-label="Parent reassurance">
      <div class="container reassurance-grid">
        <div class="reassurance-item">⚡ Instant Download</div>
        <div class="reassurance-item">🖨️ Print Unlimited Copies</div>
        <div class="reassurance-item">🌈 Kid-Safe &amp; Ad-Free</div>
        <div class="reassurance-item">🇬🇧 100% English Printable PDF</div>
      </div>
    </section>
  </main>

  <footer class="site-footer">
    <div class="container footer-inner">
      <div>
        <a href="index.html" class="brand-logo">
          <span class="brand-badge"><img src="assets/brand/logo.webp" alt="inquiry.space logo" width="44" height="44"></span>
          <span>inquiry.space</span>
        </a>
        <p class="footer-copy">Written by {esc(site['author'])} · Illustrated by {esc(site['illustrator'])} · Zero ads, 100% kid-safe static storefront.</p>
      </div>
      <div class="nav-links">
        <a href="{esc(site['defaultPayhipStore'])}" class="btn btn-payhip btn-sm" target="_blank" rel="noopener">Buy on Payhip →</a>
      </div>
    </div>
  </footer>

  <script src="assets/js/catalog.js" defer></script>
</body>
</html>
"""


def write_sitemap_and_robots(manifest: dict):
    site_url = manifest["site"]["siteUrl"].rstrip("/")
    urls = [f"  <url><loc>{site_url}/</loc><priority>1.0</priority></url>"]
    for b in manifest["books"]:
        urls.append(f"  <url><loc>{site_url}/books/{b['slug']}/</loc><priority>0.8</priority></url>")
    sitemap = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n'
        + "\n".join(urls)
        + "\n</urlset>\n"
    )
    (ROOT / "sitemap.xml").write_text(sitemap, encoding="utf-8")
    (ROOT / "robots.txt").write_text(
        f"User-agent: *\nAllow: /\nSitemap: {site_url}/sitemap.xml\n",
        encoding="utf-8",
    )


def main():
    ap = argparse.ArgumentParser(description="Build inquiry.space static GitHub Pages storefront")
    ap.add_argument("--skip-images", action="store_true", help="Skip WebP preview & cover extraction")
    ap.add_argument("--force-images", action="store_true", help="Re-extract & watermark all WebP assets")
    args = ap.parse_args()

    manifest = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    books = manifest["books"]
    site = manifest["site"]

    if not args.skip_images:
        build_images(books, force=args.force_images)

    # Generate main catalog index.html
    (ROOT / "index.html").write_text(render_index_page(manifest), encoding="utf-8")

    # Generate 1 dedicated landing page per book: books/<slug>/index.html
    BOOKS_DIR.mkdir(parents=True, exist_ok=True)
    for b in books:
        bdir = BOOKS_DIR / b["slug"]
        bdir.mkdir(parents=True, exist_ok=True)
        (bdir / "index.html").write_text(render_book_page(b, books, site), encoding="utf-8")

    write_sitemap_and_robots(manifest)
    print(f"BUILD COMPLETE: index.html + {len(books)} book pages + sitemap.xml + robots.txt")


if __name__ == "__main__":
    main()
