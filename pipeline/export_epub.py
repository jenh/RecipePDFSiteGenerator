#!/usr/bin/env python3
"""
EPUB Export Generator for Recipe Collections
Creates a valid EPUB 3.3 e-book (with EPUB 2 NCX fallback) from RecipeML XML files
using only Python stdlib + Pillow (zero extra dependencies).
"""

from datetime import datetime, timezone
import html
import io
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import uuid
import xml.etree.ElementTree as ET
import zipfile

from dotenv import load_dotenv
from PIL import Image, ImageOps

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.recipe_utils import (
    assign_recipe_chapter,
    chapter_sort_index,
    find_imagemagick_binary,
    load_book_introduction,
    parse_recipeml,
    slugify,
)

load_dotenv()

_CTRL_CHARS_RE = re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f]')


def get_config():
    """Get configuration from environment variables with defaults."""
    return {
        'collection_title': os.getenv('COLLECTION_TITLE', 'Recipe Collection'),
        'collection_subtitle': os.getenv('COLLECTION_SUBTITLE', 'A digital archive of cherished recipes'),
        'author_name': os.getenv('AUTHOR_NAME', 'Family Collection'),
        'copyright_holder': os.getenv('COPYRIGHT_HOLDER', 'Family Recipe Collection'),
    }


def esc(text):
    """Escape text for XHTML/XML 1.0 and strip disallowed control characters."""
    if not text:
        return ''
    cleaned = _CTRL_CHARS_RE.sub('', str(text))
    return html.escape(cleaned, quote=True)


def validate_xml_bytes(data, label):
    """Raise a clear error if any generated XML/XHTML document is malformed."""
    try:
        ET.fromstring(data)
    except ET.ParseError as exc:
        raise ValueError(f"Generated malformed XML in {label}: {exc}") from exc


def optimize_image_bytes(src_path, max_width=1200, quality=80):
    """Load, EXIF auto-rotate, resize, and return compressed JPEG bytes (handles HEIC)."""
    src_path = Path(src_path)
    try:
        with Image.open(src_path) as img:
            img = ImageOps.exif_transpose(img)
            rgb = img.convert('RGB')
            if rgb.width > max_width:
                new_height = int(rgb.height * (max_width / rgb.width))
                rgb = rgb.resize((max_width, new_height), Image.Resampling.LANCZOS)
            buf = io.BytesIO()
            rgb.save(buf, format='JPEG', quality=quality, optimize=True)
            return buf.getvalue()
    except Exception:
        if src_path.suffix.lower() == '.heic':
            im_bin = find_imagemagick_binary()
            if im_bin:
                with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp:
                    tmp_path = Path(tmp.name)
                try:
                    subprocess.run([im_bin, str(src_path), str(tmp_path)], check=True, capture_output=True)
                    with Image.open(tmp_path) as img:
                        img = ImageOps.exif_transpose(img)
                        rgb = img.convert('RGB')
                        if rgb.width > max_width:
                            new_height = int(rgb.height * (max_width / rgb.width))
                            rgb = rgb.resize((max_width, new_height), Image.Resampling.LANCZOS)
                        buf = io.BytesIO()
                        rgb.save(buf, format='JPEG', quality=quality, optimize=True)
                        return buf.getvalue()
                except Exception as heic_exc:
                    print(f"Warning: Could not convert HEIC {src_path}: {heic_exc}")
                finally:
                    tmp_path.unlink(missing_ok=True)
        print(f"Warning: Could not process image {src_path}")
        return None


def resolve_recipe_photo(recipe, search_dirs):
    """Find the best matching photo file for a recipe across candidate directories."""
    photo_file = recipe.get('photo_file')
    if photo_file:
        safe_name = Path(photo_file).name
        for candidate_dir in search_dirs:
            candidate = candidate_dir / safe_name
            if candidate.is_file():
                return candidate

    recipe_id = recipe.get('id', '')
    if recipe_id:
        for candidate_dir in search_dirs:
            if not candidate_dir.exists():
                continue
            for ext in ('.jpg', '.jpeg', '.png', '.JPG', '.JPEG', '.PNG', '.HEIC', '.heic'):
                candidate = candidate_dir / f"{recipe_id}{ext}"
                if candidate.is_file():
                    return candidate
    return None


def load_all_recipes(xml_dir='data/xml'):
    """Load all recipes recursively from RecipeML XML files."""
    xml_dir = Path(xml_dir)
    recipes = []
    if not xml_dir.exists():
        print(f"No XML directory found at {xml_dir}.")
        return recipes

    for xml_file in sorted(xml_dir.rglob('*.xml')):
        recipe = parse_recipeml(xml_file)
        if recipe:
            recipe['id'] = xml_file.stem
            recipes.append(recipe)

    recipes.sort(key=lambda r: (r.get('title') or '').lower())
    return recipes


def create_css():
    """Return heirloom navy (#003366) EPUB stylesheet."""
    return """@charset "utf-8";

body {
    font-family: Georgia, "Palatino Linotype", Palatino, serif;
    line-height: 1.55;
    color: #1f2937;
    margin: 0;
    padding: 0 4%;
}

h1, h2, h3, .eyebrow, .meta-label, .pill, .chapter-subtitle {
    font-family: -apple-system, BlinkMacSystemFont, "Helvetica Neue", Helvetica, Arial, sans-serif;
}

a {
    color: #1a4d80;
    text-decoration: none;
}

/* Cover & Title pages */
.cover-page {
    text-align: center;
    padding: 0;
    margin: 0;
}

.cover-image {
    max-width: 100%;
    max-height: 82%;
    height: auto;
    display: block;
    margin: 0 auto 1em auto;
    border: 1px solid #c2cfdf;
}

.cover-caption {
    font-size: 0.9em;
    color: #2c5282;
    font-style: italic;
}

.title-page {
    text-align: center;
    padding-top: 18%;
}

.title-page h1 {
    color: #003366;
    font-size: 2em;
    line-height: 1.2;
    margin: 0 0 0.45em 0;
    border-bottom: 2px solid #003366;
    padding-bottom: 0.4em;
    display: inline-block;
}

.title-subtitle {
    font-style: italic;
    color: #2c5282;
    font-size: 1.1em;
    margin: 0.6em 0 2em 0;
}

.title-meta {
    font-size: 0.95em;
    color: #4b5563;
    margin-top: 2em;
    border-top: 1px solid #c2cfdf;
    padding-top: 1em;
}

/* Introduction & Chapter dividers */
.section-heading {
    color: #003366;
    font-size: 1.55em;
    border-bottom: 2px solid #003366;
    padding-bottom: 0.25em;
    margin: 0.6em 0 1em 0;
}

.intro-body p {
    margin: 0 0 0.9em 0;
    text-align: left;
}

.chapter-page {
    padding-top: 16%;
    text-align: center;
}

.chapter-page h1 {
    color: #003366;
    font-size: 1.85em;
    margin: 0 0 0.3em 0;
}

.chapter-rule {
    width: 40%;
    height: 2px;
    background: #003366;
    border: none;
    margin: 0.6em auto 0.9em auto;
}

.chapter-subtitle {
    color: #2c5282;
    font-size: 0.95em;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    margin-bottom: 1.8em;
}

.chapter-list {
    list-style: none;
    padding: 0;
    margin: 1em auto 0 auto;
    max-width: 28em;
    text-align: left;
    border-top: 1px solid #c2cfdf;
}

.chapter-list li {
    padding: 0.35em 0.2em;
    border-bottom: 1px solid #e6edf5;
    font-size: 0.95em;
}

/* Table of contents (nav.xhtml) */
nav ol {
    list-style: none;
    padding-left: 0;
    margin: 0.4em 0;
}

nav ol ol {
    padding-left: 1.25em;
    margin: 0.2em 0 0.6em 0;
}

nav li {
    margin: 0.28em 0;
    line-height: 1.4;
}

.toc-chapter {
    font-weight: bold;
    color: #003366;
    margin-top: 0.8em;
    border-bottom: 1px solid #d0ddec;
    padding-bottom: 0.15em;
}

/* Recipe pages */
.eyebrow {
    font-size: 0.78em;
    text-transform: uppercase;
    letter-spacing: 0.08em;
    color: #2c5282;
    margin: 0 0 0.25em 0;
}

.recipe-title {
    color: #003366;
    font-size: 1.55em;
    line-height: 1.2;
    margin: 0 0 0.35em 0;
    border-bottom: 2px solid #003366;
    padding-bottom: 0.25em;
}

.recipe-meta {
    background: #f1f5fa;
    border: 1px solid #c2cfdf;
    border-radius: 4px;
    padding: 0.55em 0.8em;
    margin: 0.7em 0 0.9em 0;
    font-size: 0.88em;
    break-inside: avoid;
}

.meta-item {
    margin: 0.15em 0.9em 0.15em 0;
    display: inline-block;
}

.meta-label {
    color: #003366;
    font-weight: bold;
}

.recipe-desc {
    font-style: italic;
    color: #374151;
    margin: 0.5em 0 0.8em 0;
}

.categories {
    margin: 0.4em 0 0.8em 0;
}

.pill {
    display: inline-block;
    background: #e6edf5;
    color: #003366;
    border: 1px solid #c2cfdf;
    border-radius: 12px;
    padding: 0.1em 0.55em;
    font-size: 0.75em;
    margin: 0 0.3em 0.3em 0;
}

.recipe-photo-wrap {
    text-align: center;
    margin: 0.8em 0 1em 0;
    break-inside: avoid;
}

.recipe-photo {
    max-width: 100%;
    height: auto;
    border: 1px solid #c2cfdf;
    padding: 3px;
}

.recipe-section-heading {
    color: #003366;
    font-size: 1.08em;
    text-transform: uppercase;
    letter-spacing: 0.05em;
    border-bottom: 1px solid #c2cfdf;
    padding-bottom: 0.2em;
    margin: 1.1em 0 0.5em 0;
    break-after: avoid;
}

.ingredients-box {
    background: #f4f7fa;
    border-left: 3px solid #003366;
    padding: 0.6em 0.9em;
    margin: 0.5em 0 0.9em 0;
}

.ingredient-group-title, .direction-group-title {
    font-weight: bold;
    color: #2c5282;
    font-size: 0.92em;
    margin: 0.6em 0 0.25em 0;
}

.ingredients-list {
    margin: 0.2em 0 0.4em 0;
    padding-left: 1.2em;
}

.ingredients-list li {
    margin: 0.25em 0;
}

.directions-list {
    margin: 0.3em 0 0.6em 0;
    padding-left: 1.35em;
}

.directions-list li {
    margin: 0.5em 0;
    text-align: left;
}

.notes-box {
    background: #f1f5fa;
    border: 1px solid #c2cfdf;
    padding: 0.6em 0.85em;
    margin: 1em 0 0.8em 0;
    font-size: 0.92em;
    break-inside: avoid;
}

.notes-box p {
    margin: 0.25em 0;
}

.recipe-footer {
    border-top: 1px solid #d0ddec;
    margin-top: 1.2em;
    padding-top: 0.45em;
    font-size: 0.84em;
    color: #4b5563;
    font-style: italic;
    text-align: right;
}
"""


def wrap_xhtml(title, body_html, body_class='', extra_ns=''):
    """Wrap body HTML in a valid EPUB 3 XHTML document."""
    cls_attr = f' class="{esc(body_class)}"' if body_class else ''
    ns_attr = f' {extra_ns}' if extra_ns else ''
    return (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<!DOCTYPE html>\n'
        f'<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops"{ns_attr} xml:lang="en" lang="en">\n'
        '<head>\n'
        f'  <title>{esc(title)}</title>\n'
        '  <meta charset="utf-8"/>\n'
        '  <link rel="stylesheet" type="text/css" href="styles.css"/>\n'
        '</head>\n'
        f'<body{cls_attr}>\n'
        f'{body_html}\n'
        '</body>\n'
        '</html>\n'
    )


def render_recipe_xhtml(recipe, image_href=None, show_chapter=True):
    """Build valid XHTML for a single recipe page."""
    title = (recipe.get('title') or 'Untitled Recipe').strip()
    parts = []

    if show_chapter and recipe.get('chapter'):
        parts.append(f'<p class="eyebrow">{esc(recipe["chapter"])}</p>')

    parts.append(f'<h1 class="recipe-title">{esc(title)}</h1>')

    # Metadata bar
    meta_items = []
    if (recipe.get('yield') or '').strip():
        meta_items.append(f'<span class="meta-item"><span class="meta-label">Yield:</span> {esc(recipe["yield"][:120])}</span>')
    if (recipe.get('preptime') or '').strip():
        meta_items.append(f'<span class="meta-item"><span class="meta-label">Prep:</span> {esc(recipe["preptime"][:80])}</span>')
    if (recipe.get('cooktime') or '').strip():
        meta_items.append(f'<span class="meta-item"><span class="meta-label">Cook:</span> {esc(recipe["cooktime"][:80])}</span>')
    if meta_items:
        parts.append(f'<div class="recipe-meta">{"".join(meta_items)}</div>')

    desc = re.sub(r'\s+', ' ', recipe.get('description') or '').strip()
    if desc:
        parts.append(f'<p class="recipe-desc">{esc(desc[:2000])}</p>')

    cats = [c.strip() for c in (recipe.get('categories') or []) if c and str(c).strip()]
    if cats:
        pills = ''.join(f'<span class="pill">{esc(c)}</span>' for c in cats[:8])
        parts.append(f'<div class="categories">{pills}</div>')

    if image_href:
        parts.append(
            f'<div class="recipe-photo-wrap">'
            f'<img class="recipe-photo" src="{esc(image_href)}" alt="{esc(title)}"/>'
            f'</div>'
        )

    # Ingredients (group by section when present)
    parts.append('<h2 class="recipe-section-heading">Ingredients</h2>')
    parts.append('<div class="ingredients-box">')
    ingredients = recipe.get('ingredients') or []
    ing_blocks = []
    current_section = None
    open_list = False
    for ing in ingredients:
        amt = (ing.get('amount') or '').strip()
        unit = (ing.get('unit') or '').strip()
        item = (ing.get('item') or '').strip()
        prep = (ing.get('prep') or '').strip()
        text = ' '.join(p for p in (amt, unit, item) if p).strip()
        if prep:
            text = f'{text} ({prep})' if text else prep
        if not text:
            continue
        sec = (ing.get('section') or '').strip()
        if sec != current_section:
            if open_list:
                ing_blocks.append('</ul>')
                open_list = False
            current_section = sec
            if sec:
                ing_blocks.append(f'<p class="ingredient-group-title">{esc(sec)}</p>')
        if not open_list:
            ing_blocks.append('<ul class="ingredients-list">')
            open_list = True
        ing_blocks.append(f'<li>{esc(text)}</li>')
    if open_list:
        ing_blocks.append('</ul>')

    if ing_blocks:
        parts.extend(ing_blocks)
    else:
        parts.append('<p>No ingredients listed.</p>')
    parts.append('</div>')

    # Directions (recognize "[Section] Step" prefixes from parse_recipeml)
    parts.append('<h2 class="recipe-section-heading">Instructions</h2>')
    directions = [d.strip() for d in (recipe.get('directions') or []) if d and d.strip()]
    dir_blocks = []
    current_dir_sec = None
    open_ol = False
    for step in directions:
        match = re.match(r'^\[([^\]]+)\]\s*(.+)$', step)
        if match:
            sec, body = match.group(1).strip(), match.group(2).strip()
        else:
            sec, body = '', step
        if sec != current_dir_sec:
            if open_ol:
                dir_blocks.append('</ol>')
                open_ol = False
            current_dir_sec = sec
            if sec:
                dir_blocks.append(f'<p class="direction-group-title">{esc(sec)}</p>')
        if not open_ol:
            dir_blocks.append('<ol class="directions-list">')
            open_ol = True
        dir_blocks.append(f'<li>{esc(body)}</li>')
    if open_ol:
        dir_blocks.append('</ol>')

    if dir_blocks:
        parts.extend(dir_blocks)
    else:
        parts.append('<p>Instructions not available.</p>')

    # Notes
    notes_raw = (recipe.get('notes') or '').strip()
    if notes_raw:
        note_paras = [p.strip() for p in re.split(r'\n{2,}', notes_raw[:3000]) if p.strip()]
        note_html = ''.join(f'<p>{esc(p)}</p>' for p in note_paras)
        parts.append(f'<div class="notes-box"><p><span class="meta-label">Notes</span></p>{note_html}</div>')

    # Footer
    footer_bits = []
    source = (recipe.get('source') or 'Family Recipe').strip()
    footer_bits.append(f'Source: {esc(source)}')
    if (recipe.get('date') or '').strip():
        footer_bits.append(f'Date: {esc(recipe["date"].strip())}')
    parts.append(f'<div class="recipe-footer">{" · ".join(footer_bits)}</div>')

    return wrap_xhtml(title, '\n'.join(parts))


def generate_epub(
    output_path,
    skip_review=False,
    skip_fragments=False,
    flat=False,
    xml_dir='data/xml',
    photos_dir=None,
    title=None,
    subtitle=None,
    author=None,
    intro_file=None,
    cover_image=None,
    filename='cookbook.epub',
):
    """Generate a valid EPUB 3.3 e-book from RecipeML XML files."""
    out_arg = Path(output_path).resolve()
    if out_arg.suffix.lower() == '.epub':
        epub_path = out_arg
        epub_path.parent.mkdir(parents=True, exist_ok=True)
    else:
        out_arg.mkdir(parents=True, exist_ok=True)
        epub_path = out_arg / filename

    print("Loading recipes...")
    recipes = load_all_recipes(xml_dir=xml_dir)

    if skip_review:
        before = len(recipes)
        recipes = [r for r in recipes if not r.get('needs_review')]
        print(f"Skipping {before - len(recipes)} recipe(s) flagged for review (--skip-review)")
    elif skip_fragments:
        before = len(recipes)
        def _is_fragment_or_stub(r):
            title_l = (r.get('title') or '').strip().lower()
            return (
                not title_l
                or title_l in ('unknown', 'untitled', 'untitled recipe')
                or r.get('is_fragment')
                or len(r.get('ingredients') or []) == 0
                or len(r.get('directions') or []) == 0
            )
        recipes = [r for r in recipes if not _is_fragment_or_stub(r)]
        print(f"Skipping {before - len(recipes)} fragment/unknown/incomplete entry(ies) (--skip-fragments)")

    if not recipes:
        print("No recipes found!")
        return False

    print(f"Found {len(recipes)} recipes")

    config = get_config()
    book_title = title or config['collection_title']
    book_subtitle = subtitle or config['collection_subtitle']
    book_author = author or config['author_name']
    book_uuid = f"urn:uuid:{uuid.uuid5(uuid.NAMESPACE_URL, f'{book_title}:{book_author}:{len(recipes)}')}"
    modified_iso = datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    generation_date = datetime.now().strftime('%B %Y')

    # Sort recipes (grouped by course/chapter by default, or flat A-Z)
    if flat:
        recipes.sort(key=lambda r: (r.get('title') or '').lower())
        grouped = [(None, recipes)]
    else:
        for r in recipes:
            r['chapter'] = r.get('chapter') or assign_recipe_chapter(r)
        recipes.sort(key=lambda r: (chapter_sort_index(r['chapter']), (r.get('title') or '').lower()))
        grouped = []
        current_chap = None
        for r in recipes:
            chap = r['chapter']
            if chap != current_chap:
                current_chap = chap
                grouped.append((chap, []))
            grouped[-1][1].append(r)

    # Track zip entries under OEBPS/
    oebps_files = {}  # relative path inside OEBPS -> bytes
    manifest_items = []  # list of (id, href, media_type, properties)
    spine_ids = []

    def add_oebps_item(item_id, href, data, media_type, properties='', in_spine=False):
        if isinstance(data, str):
            raw = data.encode('utf-8')
        else:
            raw = data
        if media_type in ('application/xhtml+xml', 'application/x-dtbncx+xml', 'application/oebps-package+xml'):
            validate_xml_bytes(raw, href)
        oebps_files[href] = raw
        manifest_items.append((item_id, href, media_type, properties))
        if in_spine:
            spine_ids.append(item_id)

    # Stylesheet
    add_oebps_item('style', 'styles.css', create_css(), 'text/css')

    # Optional cover image
    has_cover = False
    if cover_image:
        cover_src = Path(cover_image)
        if cover_src.is_file():
            cover_bytes = optimize_image_bytes(cover_src, max_width=1400, quality=84)
            if cover_bytes:
                add_oebps_item('cover-img', 'images/cover.jpg', cover_bytes, 'image/jpeg', properties='cover-image')
                cover_body = (
                    '<div class="cover-page">\n'
                    '  <img class="cover-image" src="images/cover.jpg" alt="Cover"/>\n'
                    f'  <p class="cover-caption">{esc(book_title)}</p>\n'
                    '</div>'
                )
                add_oebps_item(
                    'cover',
                    'cover.xhtml',
                    wrap_xhtml(book_title, cover_body, body_class='cover-page'),
                    'application/xhtml+xml',
                    in_spine=True,
                )
                has_cover = True
                print(f"Using cover image: {cover_src.name}")
        else:
            print(f"Warning: --cover-image not found: {cover_src}")

    # Title page
    title_body = (
        '<div class="title-page">\n'
        f'  <h1>{esc(book_title)}</h1>\n'
        f'  <p class="title-subtitle">{esc(book_subtitle)}</p>\n'
        '  <div class="title-meta">\n'
        f'    <p>{esc(book_author)}</p>\n'
        f'    <p>{len(recipes)} Recipes · {esc(generation_date)}</p>\n'
        '  </div>\n'
        '</div>'
    )
    add_oebps_item(
        'title',
        'title.xhtml',
        wrap_xhtml('Title Page', title_body),
        'application/xhtml+xml',
        in_spine=True,
    )

    # Navigation placeholder (added to spine right after title page for reader convenience)
    nav_tree = []  # list of (label, href, [(child_label, child_href), ...])
    spine_ids.append('nav')

    # Introduction page (original authored intro if found)
    custom_intro = load_book_introduction(xml_dir=xml_dir, intro_file=intro_file)
    if custom_intro:
        print(f"Using original introduction ({len(custom_intro)} paragraph(s))")
        intro_paras = '\n'.join(f'  <p>{esc(p)}</p>' for p in custom_intro)
    else:
        intro_paras = (
            f'  <p>This collection contains {len(recipes)} cherished family recipes, digitally preserved '
            'for future generations. Each recipe has been carefully transcribed from original cards and books '
            'while keeping the personal touches that make these recipes special.</p>\n'
            '  <p>May these recipes bring the same joy, comfort, and delicious memories to your table '
            'as they have to ours.</p>'
        )
    intro_body = (
        '<h1 class="section-heading">Introduction</h1>\n'
        f'<div class="intro-body">\n{intro_paras}\n</div>'
    )
    add_oebps_item(
        'intro',
        'intro.xhtml',
        wrap_xhtml('Introduction', intro_body),
        'application/xhtml+xml',
        in_spine=True,
    )
    nav_tree.append(('Introduction', 'intro.xhtml', []))

    # Process recipe pages and photos
    print("Processing recipes and photos...")
    photo_sources = (Path(photos_dir),) if photos_dir else (Path('data/processed'), Path('photos'))
    recipe_idx = 0
    embedded_photos = 0

    for chap_idx, (chap_name, chap_recipes) in enumerate(grouped, start=1):
        # Assign filenames up front so chapter divider mini-list links work
        chap_entries = []
        for r in chap_recipes:
            recipe_idx += 1
            slug = slugify(r.get('title') or f'recipe-{recipe_idx}', max_length=40)
            href = f'recipe-{recipe_idx:04d}-{slug}.xhtml'
            chap_entries.append((recipe_idx, href, r))

        if chap_name:
            chap_href = f'chapter-{chap_idx:02d}.xhtml'
            count_label = f"{len(chap_entries)} {'recipe' if len(chap_entries) == 1 else 'recipes'}"
            mini_items = '\n'.join(
                f'    <li><a href="{esc(r_href)}">{esc(r.get("title") or "Untitled Recipe")}</a></li>'
                for _, r_href, r in chap_entries
            )
            chap_body = (
                '<div class="chapter-page">\n'
                f'  <h1>{esc(chap_name)}</h1>\n'
                '  <hr class="chapter-rule"/>\n'
                f'  <p class="chapter-subtitle">{esc(count_label)}</p>\n'
                f'  <ul class="chapter-list">\n{mini_items}\n  </ul>\n'
                '</div>'
            )
            add_oebps_item(
                f'chapter-{chap_idx:02d}',
                chap_href,
                wrap_xhtml(chap_name, chap_body),
                'application/xhtml+xml',
                in_spine=True,
            )
            nav_children = []
        else:
            chap_href = None
            nav_children = None

        for r_num, r_href, recipe in chap_entries:
            image_href = None
            photo_src = resolve_recipe_photo(recipe, photo_sources)
            if photo_src:
                img_bytes = optimize_image_bytes(photo_src, max_width=1200, quality=80)
                if img_bytes:
                    image_href = f'images/recipe-{r_num:04d}.jpg'
                    add_oebps_item(f'img-{r_num:04d}', image_href, img_bytes, 'image/jpeg')
                    embedded_photos += 1

            recipe_xhtml = render_recipe_xhtml(recipe, image_href=image_href, show_chapter=bool(chap_name))
            add_oebps_item(f'recipe-{r_num:04d}', r_href, recipe_xhtml, 'application/xhtml+xml', in_spine=True)

            r_title = (recipe.get('title') or 'Untitled Recipe').strip()
            if chap_name:
                nav_children.append((r_title, r_href))
            else:
                nav_tree.append((r_title, r_href, []))

        if chap_name:
            nav_tree.append((chap_name, chap_href, nav_children))

    # Build EPUB 3 nav.xhtml
    nav_items_html = []
    for label, href, children in nav_tree:
        if children:
            child_lis = '\n'.join(f'          <li><a href="{esc(c_href)}">{esc(c_label)}</a></li>' for c_label, c_href in children)
            nav_items_html.append(
                f'      <li>\n'
                f'        <a class="toc-chapter" href="{esc(href)}">{esc(label)}</a>\n'
                f'        <ol>\n{child_lis}\n        </ol>\n'
                f'      </li>'
            )
        else:
            nav_items_html.append(f'      <li><a href="{esc(href)}">{esc(label)}</a></li>')

    landmarks_items = [
        '      <li><a epub:type="toc" href="nav.xhtml">Table of Contents</a></li>',
        '      <li><a epub:type="bodymatter" href="intro.xhtml">Introduction</a></li>',
    ]
    if has_cover:
        landmarks_items.insert(0, '      <li><a epub:type="cover" href="cover.xhtml">Cover</a></li>')

    nav_body = (
        '  <h1 class="section-heading">Contents</h1>\n'
        '  <nav epub:type="toc" id="toc">\n'
        '    <ol>\n'
        + '\n'.join(nav_items_html)
        + '\n    </ol>\n'
        '  </nav>\n'
        '  <nav epub:type="landmarks" id="landmarks" hidden="hidden">\n'
        '    <ol>\n'
        + '\n'.join(landmarks_items)
        + '\n    </ol>\n'
        '  </nav>'
    )
    add_oebps_item(
        'nav',
        'nav.xhtml',
        wrap_xhtml('Contents', nav_body),
        'application/xhtml+xml',
        properties='nav',
        in_spine=False,
    )

    # Build EPUB 2 compatible toc.ncx (strict pre-order playOrder)
    play_order = 0
    ncx_points = []
    for label, href, children in nav_tree:
        play_order += 1
        parent_order = play_order
        child_xml = []
        for c_label, c_href in children:
            play_order += 1
            child_xml.append(
                f'      <navPoint id="np-{play_order}" playOrder="{play_order}">\n'
                f'        <navLabel><text>{esc(c_label)}</text></navLabel>\n'
                f'        <content src="{esc(c_href)}"/>\n'
                f'      </navPoint>'
            )
        nested = ('\n' + '\n'.join(child_xml) + '\n    ') if child_xml else ''
        ncx_points.append(
            f'    <navPoint id="np-{parent_order}" playOrder="{parent_order}">\n'
            f'      <navLabel><text>{esc(label)}</text></navLabel>\n'
            f'      <content src="{esc(href)}"/>{nested}'
            f'</navPoint>'
        )

    ncx_depth = '2' if not flat else '1'
    toc_ncx = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<ncx xmlns="http://www.daisy.org/z3986/2005/ncx/" version="2005-1">\n'
        '  <head>\n'
        f'    <meta name="dtb:uid" content="{esc(book_uuid)}"/>\n'
        f'    <meta name="dtb:depth" content="{ncx_depth}"/>\n'
        '    <meta name="dtb:totalPageCount" content="0"/>\n'
        '    <meta name="dtb:maxPageNumber" content="0"/>\n'
        '  </head>\n'
        f'  <docTitle><text>{esc(book_title)}</text></docTitle>\n'
        f'  <docAuthor><text>{esc(book_author)}</text></docAuthor>\n'
        '  <navMap>\n'
        + '\n'.join(ncx_points)
        + '\n  </navMap>\n'
        '</ncx>\n'
    )
    add_oebps_item('ncx', 'toc.ncx', toc_ncx, 'application/x-dtbncx+xml')

    # Build content.opf (EPUB 3 package document)
    manifest_lines = []
    for item_id, href, media_type, props in manifest_items:
        prop_attr = f' properties="{esc(props)}"' if props else ''
        manifest_lines.append(f'    <item id="{esc(item_id)}" href="{esc(href)}" media-type="{esc(media_type)}"{prop_attr}/>')

    spine_lines = [f'    <itemref idref="{esc(item_id)}"/>' for item_id in spine_ids]
    cover_meta = '    <meta name="cover" content="cover-img"/>\n' if has_cover else ''
    guide_cover = '    <reference type="cover" title="Cover" href="cover.xhtml"/>\n' if has_cover else ''

    content_opf = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="bookid">\n'
        '  <metadata xmlns:dc="http://purl.org/dc/elements/1.1/">\n'
        f'    <dc:identifier id="bookid">{esc(book_uuid)}</dc:identifier>\n'
        f'    <dc:title>{esc(book_title)}</dc:title>\n'
        f'    <dc:creator>{esc(book_author)}</dc:creator>\n'
        '    <dc:language>en</dc:language>\n'
        f'    <dc:description>{esc(book_subtitle)}</dc:description>\n'
        f'    <meta property="dcterms:modified">{modified_iso}</meta>\n'
        f'{cover_meta}'
        '  </metadata>\n'
        '  <manifest>\n'
        + '\n'.join(manifest_lines)
        + '\n  </manifest>\n'
        '  <spine toc="ncx">\n'
        + '\n'.join(spine_lines)
        + '\n  </spine>\n'
        '  <guide>\n'
        f'{guide_cover}'
        '    <reference type="toc" title="Contents" href="nav.xhtml"/>\n'
        '    <reference type="text" title="Introduction" href="intro.xhtml"/>\n'
        '  </guide>\n'
        '</package>\n'
    )
    validate_xml_bytes(content_opf.encode('utf-8'), 'content.opf')

    container_xml = (
        '<?xml version="1.0" encoding="utf-8"?>\n'
        '<container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container">\n'
        '  <rootfiles>\n'
        '    <rootfile full-path="OEBPS/content.opf" media-type="application/oebps-package+xml"/>\n'
        '  </rootfiles>\n'
        '</container>\n'
    )
    validate_xml_bytes(container_xml.encode('utf-8'), 'META-INF/container.xml')

    # Write EPUB ZIP archive (mimetype MUST be first entry and uncompressed)
    with zipfile.ZipFile(epub_path, 'w') as zf:
        zf.writestr('mimetype', b'application/epub+zip', compress_type=zipfile.ZIP_STORED)
        zf.writestr('META-INF/container.xml', container_xml.encode('utf-8'), compress_type=zipfile.ZIP_DEFLATED)
        zf.writestr('OEBPS/content.opf', content_opf.encode('utf-8'), compress_type=zipfile.ZIP_DEFLATED)
        for href, data in oebps_files.items():
            ctype = zipfile.ZIP_STORED if href.endswith('.jpg') else zipfile.ZIP_DEFLATED
            zf.writestr(f'OEBPS/{href}', data, compress_type=ctype)

    size_kb = epub_path.stat().st_size / 1024
    size_label = f"{size_kb / 1024:.1f} MB" if size_kb >= 1024 else f"{size_kb:.0f} KB"
    print(f"\n✓ EPUB generated successfully!")
    print(f"✓ EPUB file: {epub_path} ({size_label})")
    print(f"✓ Embedded {len(recipes)} recipes and {embedded_photos} photo(s)")
    return True


def main():
    import argparse

    parser = argparse.ArgumentParser(description='Generate EPUB e-book cookbook from RecipeML recipes')
    parser.add_argument('--output', default='exports/epub', help='Output directory or .epub file path')
    parser.add_argument('--filename', default='cookbook.epub', help='Output filename when --output is a directory')
    parser.add_argument('--xml-dir', default='data/xml', help='Input directory containing RecipeML XML files (searched recursively)')
    parser.add_argument('--photos-dir', help='Optional custom photos directory (e.g. ../OtherCollection/Recipes/Images)')
    parser.add_argument('--title', help='Override collection title from .env')
    parser.add_argument('--subtitle', help='Override collection subtitle from .env')
    parser.add_argument('--author', help='Override author name from .env')
    parser.add_argument('--intro-file', help='Optional custom introduction file (.xml with <introduction>, .txt, or .md)')
    parser.add_argument('--cover-image', help='Optional cover photo for the e-book cover page')
    parser.add_argument('--skip-review', action='store_true', help='Exclude all recipes flagged as needs_review')
    parser.add_argument('--skip-fragments', action='store_true', help='Exclude only Unknown titles, fragments, and recipes missing ingredients or instructions')
    parser.add_argument('--flat', action='store_true', help='List recipes flat A-Z instead of grouping by course/category')

    args = parser.parse_args()

    success = generate_epub(
        args.output,
        skip_review=args.skip_review,
        skip_fragments=args.skip_fragments,
        flat=args.flat,
        xml_dir=args.xml_dir,
        photos_dir=args.photos_dir,
        title=args.title,
        subtitle=args.subtitle,
        author=args.author,
        intro_file=args.intro_file,
        cover_image=args.cover_image,
        filename=args.filename,
    )
    if not success:
        exit(1)


if __name__ == '__main__':
    main()
