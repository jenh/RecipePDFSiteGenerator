# Family Recipe Collection Pipeline

A privacy-first, reusable toolkit that turns photos of handwritten recipe cards and clippings into:

- **Validated RecipeML XML** (multi-recipe & multi-page aware, anti-hallucination guardrails, clean copy-editing)
- **A local web app** with live search, category filtering, duplicate review, **Needs review** flags, photo zoom/rotate, inline editing, and single-page printing
- **A static shareable website**
- **A compact one-recipe-per-page PDF cookbook** ready to print or download directly from the web UI
- **An EPUB 3.3 e-book** (with NCX fallback, zero extra dependencies) for Apple Books, Kindle, Kobo, and Calibre

> **Privacy-first repo:** This repository commits **only the framework** plus a single synthetic demo recipe in [`examples/`](examples/). All personal family photos, OCR transcripts, XML recipes, `.env` secrets, and generated exports stay local and are ignored by Git.

### Try the Built-in Example

![Sample Brown Butter Shortbread Cookies recipe card](examples/photos/shortbread_cookies.jpg)

Want to see the finished output before scanning your own cards? Check out [`examples/`](examples/):
- Sample PDF cookbook: [`examples/demo-book/cookbook.pdf`](examples/demo-book/cookbook.pdf)
- Sample static site: [`examples/demo-website/index.html`](examples/demo-website/index.html)
- Sample OCR & RecipeML XML: [`examples/data/`](examples/data/) (see [`credits.md`](credits.md) for asset attribution)

---

## Quick Start

### Prerequisites

- **Python 3.10+** with virtual environment support
- **LLM API key** *(only needed for OCR & XML conversion — browsing, searching, editing, deduplicating, and exporting work without one)*:
  - **Google Gemini** (default): [Google AI Studio API key](https://aistudio.google.com/apikey) (`GEMINI_API_KEY`)
  - **OpenAI-compatible gateway**: OpenRouter, OpenAI, LiteLLM, Ollama, LM Studio (`OPENROUTER_API_KEY` or `OPENAI_API_KEY` + `OPENAI_MODEL`)
- **HEIC support** *(optional, for iPhone photos)*: `pillow-heif`, `heif-convert`, or ImageMagick (`magick` / `convert`)
- **LaTeX** *(optional, for PDF cookbook compilation)*: MacTeX / TeX Live (`pdflatex`)

### Setup

```bash
git clone <repository-url>
cd <repo-dir>

python3 -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
python -m pip install -r requirements.txt

cp .env.example .env
# Edit .env to customize your collection title/author and add your LLM key
```

### Launch the Web App

```bash
python web/build_frontend.py
python web/backend/app.py
```

Open **http://localhost:5001** — Flask serves both the web interface and the `/api/*` backend from a single server. *(Do **not** serve `web/frontend/` separately with `http.server`—`app.js` uses relative `/api` URLs, so a static server will return 404 for `/api/*`.)*

*(If you edit `web/frontend/index.template.html` or `.env` metadata, re-run `python web/build_frontend.py`.)*

---

## Web Interface Features

- **Live search, sort & filters:** Multi-word AND search across titles, ingredients, directions, notes, categories, and sources; dynamic category dropdown; **Sort: Title A–Z / By Course** toggle; **Dupes only** and **Needs review (N)** toggles.
- **Duplicate Detector:** Groups exact matches, same-title entries, and OCR-typo variants side-by-side with ingredient/step counts, thumbnails, **View**, and **Delete**.
- **Needs Review workflow:** Automatically surfaces entries with missing/`Unknown` titles, missing ingredients or instructions, fragments, or suspected continuations, with a **Mark reviewed** button.
- **Editing & photo lightbox:** Edit recipes inline, click photos to enlarge/rotate, and print any recipe onto one clean page with **Print Page**.
- **One-click exports:**
  - **📱 Export Website** → generates `exports/website/`
  - **📖 Export Book** → compiles a compact one-recipe-per-page PDF and auto-downloads it
  - **📥 Download Latest PDF** → downloads the already-built PDF immediately
  - **📲 Export EPUB** → builds an EPUB 3.3 e-book (with `--skip-fragments`) and auto-downloads it
  - **📥 Download Latest EPUB** → downloads the already-built EPUB immediately

---

## Scanning & Transcription Pipeline

### 1. Estimate Costs First (No API Calls Needed)

```bash
# Gemini (default: gemini-4-hydrogen)
python pipeline/ocr/process_photos.py --estimate-cost
python pipeline/ai/text_to_xml.py --estimate-cost

# OpenRouter / pinned model
python pipeline/ocr/process_photos.py --provider openrouter --model google/gemini-3.5-flash-lite --estimate-cost
python pipeline/ai/text_to_xml.py --provider openrouter --model google/gemini-3.5-flash-lite --estimate-cost

# Custom gateway model pricing override (USD per 1M tokens)
python pipeline/ai/text_to_xml.py --provider openrouter --model my-org/my-model --input-price 1.0 --output-price 3.0 --estimate-cost
```

### 2. Photo Processing & OCR (`pipeline/ocr/process_photos.py`)

Put JPG, PNG, WebP, or HEIC recipe photos in `photos/`, then run:

```bash
# Process all pending photos (skips already-transcribed files)
python pipeline/ocr/process_photos.py

# Single photo with verbose request/timing logs
python pipeline/ocr/process_photos.py --single photos/IMG_0070.jpg --verbose

# Use OpenRouter or a local Ollama/LM Studio server
python pipeline/ocr/process_photos.py --provider openrouter --model google/gemini-3.5-flash-lite
python pipeline/ocr/process_photos.py --provider openai --base-url http://localhost:11434/v1 --model qwen2.5vl

# Only convert HEIC and EXIF auto-rotate (no API calls)
python pipeline/ocr/process_photos.py --images-only

# Re-transcribe everything (back up data/ocr_output first!)
python pipeline/ocr/process_photos.py --force
```

- Uses an **archivist prompt** (accurate spelling/caps, rejoins print hyphens, marks unclear words `[?]` and cropped edges `[clipped]`, separates multiple clippings with `---`, and never invents missing text).
- Applies **EXIF auto-rotation** before transcription.
- Defaults `gemini-4-*` to **`thinking_level=low`** for speed (override with `--thinking-level {low,medium,high,xhigh}`).

### 3. OCR Text → Validated RecipeML XML (`pipeline/ai/text_to_xml.py`)

```bash
# Convert all pending OCR files (auto-pairs multi-page sequences)
python pipeline/ai/text_to_xml.py

# OpenRouter with pinned fast model + verbose output
python pipeline/ai/text_to_xml.py --provider openrouter --model google/gemini-3.5-flash-lite --verbose

# Single file or force rebuild
python pipeline/ai/text_to_xml.py --single data/ocr_output/IMG_0070.txt
python pipeline/ai/text_to_xml.py --force
```

Key guardrails:
- **Multi-page pairing:** Automatically groups `-a`/`-b`, `-1`/`-2`, and `foo`/`foo2` OCR sequences and merges continuations or duplicate shots in one call (pass `--no-group` to disable).
- **Multi-recipe extraction:** Splits multi-recipe pages into `<stem>_<slug>.xml` files with `<photo>` pointing back to the shared source image.
- **Anti-hallucination flags:** Uses Pydantic structured output (`response_format`), forbids inventing ingredients from prose, and flags fragments/continuations with `<needs_review>`, `<is_fragment>`, `<inferred_ingredients>`, and `<continuation_of>`.
- **Cookbook copy-editing:** Polishes titles (Title Case), spelling/typos, units (`tbsp`, `tsp`, `cup`, `oz`, `lb`, `pkg`, `can`), and punctuation without changing meaning or quantities.
- **Safe XML:** Renders with Jinja2 `autoescape=True` and validates every output via `ElementTree.fromstring()` before writing.

> **Tip for OpenRouter:** Avoid the `openrouter/free` meta-router for batch runs—it can route to slow/queued models or models that reject structured JSON. Pin a specific vision/text model such as `google/gemini-3.5-flash-lite` or `google/gemini-4-hydrogen`.

### 4. Safe Backend Deduplication (`pipeline/dedupe_recipes.py`)

```bash
# Preview exact/near-exact duplicates (default: dry run)
python pipeline/dedupe_recipes.py --mode exact

# Archive extra copies to backups/duplicates_<timestamp>/ (never hard-deletes)
python pipeline/dedupe_recipes.py --mode exact --apply

# Aggressive mode (also includes same-title & similar-title groups)
python pipeline/dedupe_recipes.py --mode all
```

Keeps the most complete entry in each cluster (more ingredients + steps, notes, photo, yield, categories).

### 5. Export Cookbook PDF, EPUB & Static Website

```bash
# One-recipe-per-page PDF cookbook (includes all XML files in data/xml/)
python pipeline/export_book.py --output exports/book

# Recommended for printing: skip Unknown titles, fragments, and entries missing ingredients or steps
python pipeline/export_book.py --output exports/book --skip-fragments

# Strictest filter: exclude everything flagged as Needs review (even minor OCR uncertainties)
python pipeline/export_book.py --output exports/book --skip-review

# Plain alphabetical order (instead of course chapters + divider pages)
python pipeline/export_book.py --output exports/book --skip-fragments --flat

# EPUB 3.3 e-book (same flags: --skip-fragments, --skip-review, --flat, --xml-dir, --photos-dir, --title, --subtitle, --author, --intro-file, --cover-image)
python pipeline/export_epub.py --output exports/epub --skip-fragments

# Static website with single-page print styles (supports client-side search, filter, sort)
python pipeline/export_website.py --output exports/website
```

- By default, `export_book.py` and `export_epub.py` group recipes into classic cookbook courses (*Appetizers & Dips*, *Soups, Stews & Gumbos*, *Seafood*, *Poultry & Meat*, *Sides & Casseroles*, *Breads & Breakfast*, *Sauces & Fundamentals*, *Desserts & Sweets*) with chapter dividers, a clean single-column **Contents**, and one recipe per page/screen.
- Both also auto-pick up original `<introduction>` text (or `--intro-file`) and optional cover photos (`--cover-image`).
- `export_epub.py` uses only Python stdlib + Pillow (zero extra installs), embeds EXIF-rotated/compressed photos, and validates every generated XHTML/OPF/NCX file.

> **Why did my book count differ?** Running `export_book.py` without flags prints *every* XML in `data/xml/` (including clipped `Unknown` scraps and method-only notes). Use `--skip-fragments` for a clean printable cookbook containing only complete recipes.

If `pdflatex` isn't installed, `export_book.py` still writes `exports/book/cookbook.tex` so you can compile on Overleaf or elsewhere. See `exports/book/COMPILE_INSTRUCTIONS.md`.

---

## Directory Structure

```text
.
├── .agents/skills/recipe-pipeline/  # Agent skill runbook for this project
├── .env.example                     # Safe config template (copy to .env)
├── pipeline/
│   ├── recipe_utils.py              # Shared XML, photo, review & dupe helpers
│   ├── llm_client.py                # Gemini + OpenAI-compat client & cost estimator
│   ├── dedupe_recipes.py            # Safe archival deduplicator CLI
│   ├── export_book.py               # One-recipe-per-page LaTeX/PDF exporter
│   ├── export_epub.py               # EPUB 3.3 e-book exporter (stdlib + Pillow)
│   ├── export_website.py            # Static website exporter
│   ├── ocr/process_photos.py        # EXIF rotation, HEIC conversion & OCR
│   └── ai/text_to_xml.py            # Multi-page grouping & RecipeML converter
├── templates/
│   └── xml/recipeml_template.xml    # RecipeML Jinja2 template
├── web/
│   ├── build_frontend.py            # Builds index.html from template + .env
│   ├── frontend/
│   │   ├── index.template.html      # Tracked frontend source of truth
│   │   └── app.js                   # Search, dupes, review, edit, print & download
│   └── backend/app.py               # Single-server Flask API + static frontend
├── photos/                          # Local only (ignored by git)
├── data/                            # Local only (ignored by git)
└── exports/                         # Local only (ignored by git)
```

---

## What Goes in Git (and What Doesn't)

**Committed (framework):**
- `pipeline/`, `web/backend/`, `web/build_frontend.py`, `web/frontend/index.template.html`, `web/frontend/app.js`
- `templates/xml/recipeml_template.xml`
- `.env.example`, `.gitignore`, `requirements.txt`, `README.md`, `ARCHITECTURE.md`, `credits.md`
- `.agents/skills/recipe-pipeline/SKILL.md`
- `examples/` (synthetic copyright-free demo recipe, PDF, and static site)
- Empty directory `.gitkeep` files and `exports/book/COMPILE_INSTRUCTIONS.md`

**Ignored (private family data & generated files):**
- `.env` and API keys
- `photos/`, `non-recipe-photos/`, `To_DO/`, `backups/`, `tmp/`, `tmp-small/`
- `data/originals/*`, `data/processed/*`, `data/ocr_output/*`, `data/xml/*`
- `exports/book/*` (including `.pdf` and `.tex`), `exports/epub/*` (including `.epub`), and `exports/website/*`
- `web/frontend/index.html` and `templates/website/*` (generated from `.env` metadata)
- Local scratch files (`.aider*`, `autogen-*.md`, `TODO.txt`)

> **Important if family files were already committed previously:** `.gitignore` only prevents *future* tracking. To untrack already-committed personal files without deleting them locally, run:
> ```bash
> git rm -r --cached photos data/originals data/processed data/ocr_output data/xml exports/book exports/website web/frontend/index.html templates/website
> git add photos/.gitkeep data/*/.gitkeep exports/*/.gitkeep templates/website/.gitkeep .gitignore
> ```
> *(If this repo is public and personal photos/PDFs were in past Git history, rewrite history or create a fresh framework-only repo before pushing!)*

---

## License

MIT / Personal use — adapt freely for your own family recipe collection.
