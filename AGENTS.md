# Agent Instructions — Family Recipe Collection Pipeline

This repository is a **framework-only** toolkit for digitizing handwritten recipe cards into validated RecipeML XML, a local Flask web app, a static website, a one-recipe-per-page PDF cookbook, and an EPUB 3.3 e-book.

For the detailed step-by-step runbook, see [`.agents/skills/recipe-pipeline/SKILL.md`](.agents/skills/recipe-pipeline/SKILL.md).

## Hard Rules (Always Follow)

1. **Privacy first — never commit family data or secrets:**
   - Keep `photos/`, `non-recipe-photos/`, `To_DO/`, `backups/`, `tmp/`, `tmp-small/`, `data/originals/*`, `data/processed/*`, `data/ocr_output/*`, `data/xml/*`, `exports/book/*` (except `.gitkeep` and `COMPILE_INSTRUCTIONS.md`), `exports/epub/*` (except `.gitkeep`), `exports/website/*` (except `.gitkeep`), and `.env` out of Git.
   - Never commit generated `web/frontend/index.html` or `templates/website/*.html` (they bake in collection names/authors from `.env`).
   - Edit `web/frontend/index.template.html` (never `index.html`) and rebuild with `python web/build_frontend.py`.
   - Never print or commit API key values.

2. **Single-server web launch only:**
   - Run `python web/backend/app.py` and open **http://localhost:5001** (or `http://127.0.0.1:5001`).
   - `web/frontend/app.js` uses relative `API_BASE = '/api'`. Do **not** serve `web/frontend/` with a separate static server like `python -m http.server 8000`—`/api/*` requests will 404.

3. **Modern LLM SDK & models only:**
   - Use `pipeline/llm_client.py` (supports `google-genai >= 3.5.0` Interactions API defaulting to `gemini-4-hydrogen` with `thinking_level=low`, and OpenAI-compatible gateways like OpenRouter via `--provider openrouter` / `--provider openai --base-url <url>`).
   - Never reintroduce deprecated `google-generativeai` or `gemini-2.5-flash`.
   - Avoid `openrouter/free` for batch runs (unreliable routing/schema failures); pin a specific model like `google/gemini-3.5-flash-lite` or `google/gemini-4-hydrogen`.
   - On OpenRouter, keep `json_object` mode, `temperature=0.0`, `max_tokens=4096`, and `reasoning: {"effort": "low"}` for `gemini-4-*` (prevents runaway loops and truncated fragments).

4. **Safe data & export conventions:**
   - Always run `--estimate-cost` before bulk LLM runs and back up `data/ocr_output` + `data/xml` before `--force`.
   - Always dry-run `pipeline/dedupe_recipes.py` before passing `--apply` (archives extras to `backups/duplicates_<timestamp>/`).
   - Use `python pipeline/export_book.py --output exports/book --skip-fragments` for printable cookbooks (and `python pipeline/export_epub.py --output exports/epub --skip-fragments` for EPUB 3.3 e-books) to exclude `Unknown`, fragments, and 0-ingredient/0-step stubs while keeping real complete recipes. Use `--skip-review` for the strictest filter, or `--flat` for plain A–Z instead of course chapters + divider pages.
   - Keep `export_epub.py` dependency-free (stdlib + Pillow only), with `mimetype` stored first and uncompressed (`ZIP_STORED`), XML validation via `ET.fromstring()`, and numeric/literal UTF-8 characters (no HTML named entities like `&middot;`).
   - Keep `errors='replace'` on `pdflatex` stdout decoding, field-length caps in `text_to_xml.py` / `export_book.py`, and `\begin{minipage}[t]` + `\resizebox*{!}{8.5in}` inside `\fitrecipebody` so no recipe splits across pages.
   - Keep any new XML fields in sync across `pipeline/recipe_utils.py`, `templates/xml/recipeml_template.xml`, and `pipeline/ai/text_to_xml.py`.
   - Escape all dynamic strings in `web/frontend/app.js` with `escapeHtml()`.
   - Log any new demo/documentation assets in `credits.md`.

5. **Python venv note:**
   - If the project directory was moved, `venv/bin/pip` may have a stale shebang—use `venv/bin/python -m pip` instead.

## Quick Verification Checklist

```bash
venv/bin/python web/build_frontend.py
node --check web/frontend/app.js
venv/bin/python -m py_compile pipeline/*.py pipeline/ocr/*.py pipeline/ai/*.py web/build_frontend.py web/backend/app.py
venv/bin/python pipeline/export_book.py --output exports/book --skip-fragments
venv/bin/python pipeline/export_epub.py --output exports/epub --skip-fragments
```
Confirm `0` LaTeX error lines (`grep -c "^!" exports/book/cookbook.log`) and consecutive recipe pages (no multi-page spills).
