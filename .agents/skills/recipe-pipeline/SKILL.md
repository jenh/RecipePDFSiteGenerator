---
name: recipe-pipeline
description: >-
  Run, audit, deduplicate, troubleshoot, and export family recipe collections in
  this repository (OCR transcription, multi-page RecipeML XML conversion, cost
  estimation, duplicate cleanup, web UI, and one-recipe-per-page PDF cookbook
  exports). Use whenever working on photos, OCR, XML, LLM providers, exports,
  or git privacy checks in this repo.
---

# Recipe Collection Pipeline Skill

Use this workflow when working inside this repository.

## Core Privacy Rule (Always Enforce)

This repository is a **framework-only** template. **Never** commit or copy private family data into tracked files:
- Never commit `photos/`, `non-recipe-photos/`, `To_DO/`, `data/originals/`, `data/processed/`, `data/ocr_output/`, `data/xml/`, `exports/book/*` (except `.gitkeep` and `COMPILE_INSTRUCTIONS.md`), `exports/website/*` (except `.gitkeep`), `backups/`, `tmp/`, `tmp-small/`, or `.env`.
- Never commit generated `web/frontend/index.html` or `templates/website/*.html` because they bake in collection titles/authors from `.env`.
- Always edit `web/frontend/index.template.html` (not `index.html`) and rebuild with `python web/build_frontend.py`.
- Never print API keys or secret values from `.env` or shell variables.

## Standard Pipeline Architecture

- `pipeline/recipe_utils.py`: Shared RecipeML parsing/saving, `<photo>` lookup, path sanitization, review-flag computation (`compute_review_reasons`), and duplicate detection (`detect_duplicate_groups`).
- `pipeline/llm_client.py`: Unified client supporting:
  - **Gemini (default):** `google-genai >= 3.5.0` Interactions API (`gemini-4-hydrogen`, `thinking_level=low` by default; `GEMINI_API_KEY`).
  - **OpenAI-compatible gateways:** `--provider openrouter` or `--provider openai --base-url <url>` (`OPENROUTER_API_KEY` / `OPENAI_API_KEY` + `OPENAI_MODEL`).
  - Zero-API-call cost estimation (`print_cost_estimate`, `MODEL_PRICING_PER_1M`).
- `pipeline/ocr/process_photos.py`: EXIF auto-rotation + HEIC conversion (`pillow-heif` → `heif-convert` → ImageMagick `magick`/`convert`) + archivist OCR prompt. Skips existing `.txt` unless `--force`.
- `pipeline/ai/text_to_xml.py`: Auto-pairs multi-page OCR sequences (`-a`/`-b`, `-1`/`-2`, `foo`/`foo2`), enforces Pydantic structured output (`RecipeExtractionResult`), copy-edits titles/grammar/units without inventing ingredients, sets review flags (`is_fragment`, `inferred_ingredients`, `continuation_of`, `needs_review`), escapes XML with Jinja2 `autoescape=True`, and validates via `ET.fromstring()`.
- `pipeline/dedupe_recipes.py`: CLI deduplicator using the same detector as the web UI. Defaults to dry-run and `--mode exact`; `--apply` archives extra copies to `backups/duplicates_<timestamp>/` (never hard-deletes).
- `pipeline/export_book.py`: Generates a compact **one-recipe-per-page** LaTeX/PDF cookbook with full-width `Contents` heading + rule above a 2-column TOC (`\setcounter{secnumdepth}{0}`), auto-optimized embedded images (`max_width=1200`, `quality=78`), hard field-length caps (prevents `pdflatex` `bufsize` errors), and `\fitrecipebody` (`\resizebox*{!}{8.5in}`) so no recipe splits across pages. Supports:
  - `--skip-fragments` *(recommended for printable books)*: excludes `Unknown`/untitled entries, `is_fragment=true` snippets, and recipes missing ingredients or directions—while keeping real complete recipes that only have minor review notes.
  - `--skip-review`: excludes *every* recipe with `needs_review=true` (strictest filter).
- `pipeline/export_website.py`: Generates static family website with single-page `@media print` styles.
- `web/backend/app.py`: Single-server Flask app serving both `web/frontend/` and `/api/*` on `http://localhost:5001` (with `/api/recipes`, `/api/duplicates`, `/api/export/book`, `/api/export/book/download`, and `Cache-Control: no-store` on frontend assets).

## Safe End-to-End Runbook

1. **Estimate cost before running LLM calls:**
   ```bash
   venv/bin/python pipeline/ocr/process_photos.py --estimate-cost --provider openrouter --model google/gemini-3.5-flash-lite
   venv/bin/python pipeline/ai/text_to_xml.py --estimate-cost --provider openrouter --model google/gemini-3.5-flash-lite
   ```
   Avoid `openrouter/free` for bulk runs—it randomly routes to slow/queued models that may reject `json_schema`. Use a pinned model such as `google/gemini-3.5-flash-lite` or `google/gemini-4-hydrogen`.

2. **Back up before `--force` rebuilds:**
   ```bash
   mkdir -p backups/pre_rebuild && cp -r data/ocr_output data/xml backups/pre_rebuild/
   ```

3. **Run OCR and inspect dish photos:**
   ```bash
   venv/bin/python pipeline/ocr/process_photos.py --single "photos/<file>" --verbose
   ```
   Move non-text photos (e.g., finished dish photos) into `non-recipe-photos/`.

4. **Convert OCR → validated RecipeML XML:**
   ```bash
   venv/bin/python pipeline/ai/text_to_xml.py --provider openrouter --model google/gemini-3.5-flash-lite --verbose
   ```

5. **Deduplicate safely:**
   ```bash
   venv/bin/python pipeline/dedupe_recipes.py --mode exact
   venv/bin/python pipeline/dedupe_recipes.py --mode exact --apply
   ```

6. **Build frontend & run web app:**
   ```bash
   venv/bin/python web/build_frontend.py
   venv/bin/python web/backend/app.py
   ```
   Note: use `venv/bin/python -m pip` instead of `venv/bin/pip` if a venv directory was moved.

7. **Export & verify cookbook PDF:**
   ```bash
   # Recommended for printing (skips Unknown/fragment/incomplete stubs)
   venv/bin/python pipeline/export_book.py --output exports/book --skip-fragments
   ```
   Use `--skip-review` only if you want to exclude *every* `needs_review` entry (including complete recipes with minor OCR notes). Running with no flag includes all XML files in `data/xml/`.
   Check `exports/book/cookbook.log` for `0` lines matching `^!` and verify `exports/book/cookbook.aux` has consecutive recipe page numbers (no multi-page spills).

## Editing Checklist

- When adding or modifying XML fields, update `pipeline/recipe_utils.py`, `templates/xml/recipeml_template.xml`, and `pipeline/ai/text_to_xml.py` together.
- When updating the web UI, edit `web/frontend/index.template.html` and `web/frontend/app.js`, then run `venv/bin/python web/build_frontend.py`. Always escape dynamic values with `escapeHtml()`.
- Keep `pipeline/export_book.py` reading `pdflatex` stdout with `errors='replace'` to avoid T1-encoding `UnicodeDecodeError`.
- Keep `\fitrecipebody` using `\begin{minipage}[t]` + `\resizebox*{!}{...}` so total height (including depth) scales accurately.
