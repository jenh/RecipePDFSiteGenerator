#!/usr/bin/env python3
"""
Shared RecipeML parsing, saving, photo lookup, and helper utilities.
Used by the web backend, AI XML generator, website exporter, and book exporter.
"""

from datetime import datetime
from difflib import SequenceMatcher
from pathlib import Path
import re
import shutil
import unicodedata
import xml.etree.ElementTree as ET

PHOTO_EXTENSIONS = ('.jpg', '.jpeg', '.png', '.HEIC')


def sanitize_filename(name):
    """Return a safe single path component (no directory traversal)."""
    if not name:
        return ''
    return Path(str(name)).name


def slugify(text, max_length=48):
    """Create a filesystem-safe slug from a recipe title."""
    cleaned = re.sub(r'[^a-z0-9]+', '_', (text or '').lower()).strip('_')
    return (cleaned[:max_length].rstrip('_')) or 'recipe'


def _clean_elem_text(elem):
    """Return flattened whitespace-normalized inner text of an XML element."""
    if elem is None:
        return ''
    return re.sub(r'\s+', ' ', ''.join(elem.itertext())).strip()


def _parse_single_ing(ing, section=''):
    """Parse one <ing> element including optional <prep>, <ing-note>, and <alt-ing>."""
    ingredient = {'item': '', 'amount': '', 'unit': '', 'prep': ''}
    if section:
        ingredient['section'] = section

    amt = ing.find('amt')
    if amt is not None:
        qty = amt.find('qty')
        unit = amt.find('unit')
        if qty is not None:
            ingredient['amount'] = _clean_elem_text(qty)
        if unit is not None:
            ingredient['unit'] = _clean_elem_text(unit)

    item = ing.find('item')
    if item is not None:
        ingredient['item'] = _clean_elem_text(item)

    prep_parts = []
    prep = ing.find('prep')
    if prep is not None:
        prep_text = _clean_elem_text(prep)
        if prep_text:
            prep_parts.append(prep_text)

    alt_items = []
    for alt in ing.findall('alt-ing'):
        alt_text = _clean_elem_text(alt.find('item') if alt.find('item') is not None else alt)
        if alt_text:
            alt_items.append(alt_text)
    if alt_items:
        prep_parts.append('or ' + ' / '.join(alt_items))

    for ing_note in ing.findall('ing-note'):
        note_text = _clean_elem_text(ing_note)
        if note_text:
            prep_parts.append(note_text)

    if prep_parts:
        ingredient['prep'] = '; '.join(prep_parts)

    return ingredient


def parse_recipeml(xml_path):
    """Parse a RecipeML XML file (supporting both <recipeml><recipe> and bare <recipe>)."""
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()

        recipe_elem = root if root.tag == 'recipe' else root.find('.//recipe')
        if recipe_elem is None:
            return None

        head = recipe_elem.find('head')
        if head is None:
            return None

        recipe = {
            'title': _clean_elem_text(head.find('title')),
            'source': _clean_elem_text(head.find('source')),
            'date': _clean_elem_text(head.find('date')),
            'description': _clean_elem_text(head.find('description')),
            'yield': _clean_elem_text(head.find('yield')),
            'preptime': _clean_elem_text(head.find('preptime')),
            'cooktime': _clean_elem_text(head.find('cooktime')),
            'categories': [],
            'needs_review': (head.findtext('needs_review', '') or '').strip().lower() == 'true',
            'review_reason': (head.findtext('review_reason', '') or '').strip(),
            'is_fragment': (head.findtext('is_fragment', '') or '').strip().lower() == 'true',
            'inferred_ingredients': (head.findtext('inferred_ingredients', '') or '').strip().lower() == 'true',
            'continuation_of': (head.findtext('continuation_of', '') or '').strip(),
        }

        photo_ref = head.findtext('photo', '')
        if not photo_ref:
            img_elem = recipe_elem.find('.//media/image')
            if img_elem is not None:
                photo_ref = img_elem.attrib.get('src', '') or (img_elem.text or '')
        if photo_ref:
            recipe['photo_file'] = sanitize_filename(photo_ref)

        categories = head.find('categories')
        if categories is not None:
            recipe['categories'] = [
                _clean_elem_text(cat) for cat in categories.findall('cat') if _clean_elem_text(cat)
            ]

        # Ingredients: support both flat <ing> and grouped <ing-div> sections
        ingredients_elem = recipe_elem.find('ingredients')
        recipe['ingredients'] = []
        if ingredients_elem is not None:
            for child in ingredients_elem:
                if child.tag == 'ing':
                    recipe['ingredients'].append(_parse_single_ing(child))
                elif child.tag == 'ing-div':
                    div_title = _clean_elem_text(child.find('title'))
                    for ing in child.findall('ing'):
                        recipe['ingredients'].append(_parse_single_ing(ing, section=div_title))

        # Directions: support both flat <step> and grouped <dir-div> sections
        directions_elem = recipe_elem.find('directions')
        recipe['directions'] = []
        if directions_elem is not None:
            for child in directions_elem:
                if child.tag == 'step':
                    text = _clean_elem_text(child)
                    if text:
                        recipe['directions'].append(text)
                elif child.tag == 'dir-div':
                    div_title = _clean_elem_text(child.find('title'))
                    for step in child.findall('step'):
                        text = _clean_elem_text(step)
                        if text:
                            prefix = f"[{div_title}] " if div_title else ''
                            recipe['directions'].append(f"{prefix}{text}")

        # Collect ALL <note> elements across the recipe, plus optional <equipment> tools
        notes_parts = []
        seen_notes = set()
        for note_elem in recipe_elem.findall('.//note'):
            text = _clean_elem_text(note_elem)
            if text and text not in seen_notes:
                seen_notes.add(text)
                notes_parts.append(text)

        tools = [_clean_elem_text(tool) for tool in recipe_elem.findall('.//equipment/tool')]
        tools = [t for t in tools if t]
        if tools:
            notes_parts.append('Equipment: ' + ', '.join(tools))

        recipe['notes'] = '\n\n'.join(notes_parts)

        # Attach derived review reasons (handles both explicit XML tags and older recipes)
        derived_reasons = compute_review_reasons(recipe)
        if derived_reasons:
            recipe['needs_review'] = True
            if not recipe.get('review_reason'):
                recipe['review_reason'] = '; '.join(derived_reasons)
        recipe['review_reasons'] = derived_reasons

        # Attach cookbook course / chapter for consistent grouping across UI and exports
        recipe['chapter'] = assign_recipe_chapter(recipe)

        return recipe

    except Exception as e:
        print(f"Error parsing XML {xml_path}: {e}")
        return None


def save_recipeml(recipe_data, xml_path):
    """Save a recipe dict to a well-formed RecipeML XML file."""
    try:
        recipeml = ET.Element('recipeml', version='0.5')
        recipe_elem = ET.SubElement(recipeml, 'recipe')

        head = ET.SubElement(recipe_elem, 'head')
        ET.SubElement(head, 'title').text = str(recipe_data.get('title', ''))
        ET.SubElement(head, 'version').text = '1.0'
        ET.SubElement(head, 'source').text = str(recipe_data.get('source', 'Family Recipe'))
        ET.SubElement(head, 'date').text = str(
            recipe_data.get('date') or datetime.now().strftime('%Y-%m-%d')
        )
        ET.SubElement(head, 'description').text = str(recipe_data.get('description', ''))
        ET.SubElement(head, 'yield').text = str(recipe_data.get('yield', ''))
        ET.SubElement(head, 'preptime').text = str(recipe_data.get('preptime', ''))
        ET.SubElement(head, 'cooktime').text = str(recipe_data.get('cooktime', ''))

        photo_file = sanitize_filename(recipe_data.get('photo_file', ''))
        if photo_file:
            ET.SubElement(head, 'photo').text = photo_file

        if recipe_data.get('needs_review'):
            ET.SubElement(head, 'needs_review').text = 'true'
        if (recipe_data.get('review_reason') or '').strip():
            ET.SubElement(head, 'review_reason').text = str(recipe_data['review_reason']).strip()
        if recipe_data.get('is_fragment'):
            ET.SubElement(head, 'is_fragment').text = 'true'
        if recipe_data.get('inferred_ingredients'):
            ET.SubElement(head, 'inferred_ingredients').text = 'true'
        if (recipe_data.get('continuation_of') or '').strip():
            ET.SubElement(head, 'continuation_of').text = str(recipe_data['continuation_of']).strip()

        categories_list = [c for c in recipe_data.get('categories', []) if c and str(c).strip()]
        if categories_list:
            categories = ET.SubElement(head, 'categories')
            for category in categories_list:
                ET.SubElement(categories, 'cat').text = str(category).strip()

        ingredients = ET.SubElement(recipe_elem, 'ingredients')
        for ingredient in recipe_data.get('ingredients', []):
            ing = ET.SubElement(ingredients, 'ing')
            amount = str(ingredient.get('amount', '') or '').strip()
            unit = str(ingredient.get('unit', '') or '').strip()
            if amount or unit:
                amt = ET.SubElement(ing, 'amt')
                if amount:
                    ET.SubElement(amt, 'qty').text = amount
                if unit:
                    ET.SubElement(amt, 'unit').text = unit

            ET.SubElement(ing, 'item').text = str(ingredient.get('item', '') or '')

            prep = str(ingredient.get('prep', '') or '').strip()
            if prep:
                ET.SubElement(ing, 'prep').text = prep

        directions = ET.SubElement(recipe_elem, 'directions')
        for step in recipe_data.get('directions', []):
            step_text = str(step or '').strip()
            if step_text:
                ET.SubElement(directions, 'step').text = step_text

        notes = str(recipe_data.get('notes', '') or '').strip()
        if notes:
            ET.SubElement(recipe_elem, 'note').text = notes

        xml_path = Path(xml_path)
        xml_path.parent.mkdir(parents=True, exist_ok=True)
        tree = ET.ElementTree(recipeml)
        ET.indent(tree, space='  ', level=0)
        tree.write(xml_path, encoding='utf-8', xml_declaration=True)
        return True

    except Exception as e:
        print(f"Error saving XML {xml_path}: {e}")
        return False


def find_photo_filename(recipe_id, recipe=None, processed_dir=Path('data/processed'), originals_dir=Path('photos')):
    """Return the matched photo filename (basename only) or None."""
    processed_dir = Path(processed_dir)
    originals_dir = Path(originals_dir)

    if recipe and recipe.get('photo_file'):
        safe_name = sanitize_filename(recipe['photo_file'])
        if (processed_dir / safe_name).exists() or (originals_dir / safe_name).exists():
            return safe_name

    for directory in (processed_dir, originals_dir):
        if not directory.exists():
            continue
        for ext in PHOTO_EXTENSIONS:
            candidate = f"{recipe_id}{ext}"
            if (directory / candidate).exists():
                return candidate

    return None


def find_imagemagick_binary():
    """Return ImageMagick v7 ('magick') or v6 ('convert') binary path, or None."""
    return shutil.which('magick') or shutil.which('convert')


def _extract_intro_paragraphs_from_xml(xml_path):
    """Extract paragraph list from an <introduction> tag in a master RecipeML XML file."""
    try:
        root = ET.parse(xml_path).getroot()
    except Exception:
        return None

    intro_elem = root.find('.//introduction')
    if intro_elem is None:
        return None

    paragraphs = []
    p_elems = intro_elem.findall('p')
    if p_elems:
        for p in p_elems:
            text = _clean_elem_text(p)
            if text:
                paragraphs.append(text)
    else:
        text = _clean_elem_text(intro_elem)
        if text:
            paragraphs.append(text)

    return paragraphs or None


def load_book_introduction(xml_dir='data/xml', intro_file=None):
    """
    Find an authored cookbook introduction (returns list of paragraphs or None).
    Checks:
      1. Explicit intro_file (.xml with <introduction>, or plain text/markdown).
      2. Top-level *.xml inside xml_dir containing an <introduction> element.
      3. introduction.txt / intro.txt / introduction.md in xml_dir or its parent.
    """
    if intro_file:
        p = Path(intro_file)
        if not p.exists():
            print(f"Warning: --intro-file not found: {p}")
            return None
        if p.suffix.lower() == '.xml':
            return _extract_intro_paragraphs_from_xml(p)
        raw = p.read_text(encoding='utf-8').strip()
        paras = [re.sub(r'\s+', ' ', block).strip() for block in re.split(r'\n\s*\n', raw) if block.strip()]
        return paras or None

    xml_dir = Path(xml_dir)
    if xml_dir.exists():
        for xml_file in sorted(xml_dir.glob('*.xml')):
            paras = _extract_intro_paragraphs_from_xml(xml_file)
            if paras:
                return paras

        for candidate_dir in (xml_dir, xml_dir.parent):
            for name in ('introduction.txt', 'intro.txt', 'introduction.md'):
                candidate = candidate_dir / name
                if candidate.is_file():
                    raw = candidate.read_text(encoding='utf-8').strip()
                    paras = [re.sub(r'\s+', ' ', block).strip() for block in re.split(r'\n\s*\n', raw) if block.strip()]
                    if paras:
                        return paras

    return None


# Classic cookbook course order (first matching rule wins for primary chapter)
BOOK_CHAPTERS = [
    'Appetizers & Dips',
    'Soups, Stews & Gumbos',
    'Seafood',
    'Poultry & Meat',
    'Sides & Casseroles',
    'Breads & Breakfast',
    'Sauces & Fundamentals',
    'Desserts & Sweets',
    'Other Favorites',
]

_CHAPTER_RULES = [
    ('Appetizers & Dips', ('appetizer', 'dip', 'bruschetta', 'croquette', 'pate', 'pâté', 'starter', 'snack')),
    ('Soups, Stews & Gumbos', ('soup', 'stew', 'gumbo', 'bisque', 'bouillabaisse', 'gazpacho', 'chowder')),
    ('Desserts & Sweets', ('dessert', 'cake', 'pie', 'cheesecake', 'cookie', 'candy', 'praline', 'custard', 'pudding', 'gelato', 'frozen dessert', 'tarte', 'brownie', 'sweet', 'pastry', 'meringue', 'genoise', 'choux')),
    ('Sauces & Fundamentals', ('sauce', 'gravy', 'marinade', 'glaze', 'filling', 'hollandaise', 'bearnaise', 'creme patissiere')),
    ('Breads & Breakfast', ('bread', 'roll', 'breakfast', 'brunch', 'crepe', 'pancake', 'omelette', 'cornbread', 'gallete')),
    ('Seafood', ('seafood', 'fish', 'shrimp', 'crab', 'oyster', 'crawfish', 'lobster', 'trout', 'redfish', 'red fish')),
    ('Poultry & Meat', ('poultry', 'chicken', 'turkey', 'duck', 'pork', 'beef', 'veal', 'steak', 'meat', 'jambalaya', 'grillades', 'fajita')),
    ('Sides & Casseroles', ('side dish', 'casserole', 'salad', 'vegetable', 'bean', 'potato', 'rice', 'pasta', 'dressing', 'spinach', 'artichoke', 'asparagus', 'zucchini')),
]


def assign_recipe_chapter(recipe):
    """Assign one primary cookbook chapter from a recipe's categories and title."""
    raw_cats = ' '.join(str(c).lower().strip() for c in (recipe.get('categories') or []) if c)
    title_l = (recipe.get('title') or '').lower()

    # Check explicit category tags first (with singular/plural substring matching)
    if raw_cats:
        # Handle "main dish" containing nothing meat-specific by checking specific chapters first
        for chapter, keywords in _CHAPTER_RULES:
            if any(k in raw_cats for k in keywords):
                return chapter

    # Fallback: infer from title keywords
    for chapter, keywords in _CHAPTER_RULES:
        if any(k in title_l for k in keywords):
            return chapter

    # If labeled Main Dish/Entree with no specific protein, place in Poultry & Meat
    if any(k in raw_cats for k in ('main dish', 'main course', 'entree', 'entrée')):
        return 'Poultry & Meat'

    return 'Other Favorites'


def chapter_sort_index(chapter):
    """Return numeric sort order for a cookbook chapter name."""
    try:
        return BOOK_CHAPTERS.index(chapter)
    except ValueError:
        return len(BOOK_CHAPTERS)


def compute_review_reasons(recipe):
    """Return list of human-readable review flags for incomplete, unknown, or fragment recipes."""
    reasons = []
    title = (recipe.get('title') or '').strip()
    title_l = title.lower()
    if not title or title_l in ('unknown', 'untitled', 'untitled recipe'):
        reasons.append('Missing or Unknown title')

    if len(recipe.get('ingredients') or []) == 0:
        reasons.append('No ingredients listed')

    if len(recipe.get('directions') or []) == 0:
        reasons.append('No instructions listed')

    if recipe.get('is_fragment'):
        reasons.append('Marked as fragment / continuation')

    if recipe.get('inferred_ingredients'):
        reasons.append('Ingredients inferred from prose (no explicit list)')

    continuation_of = (recipe.get('continuation_of') or '').strip()
    if continuation_of:
        reasons.append(f'Possible continuation of {continuation_of}')
    elif title_l.startswith('another ') or 'continued' in title_l or 'page 2' in title_l:
        reasons.append('Title suggests a continuation or variant note')

    explicit_reason = (recipe.get('review_reason') or '').strip()
    if explicit_reason and explicit_reason not in reasons:
        reasons.insert(0, explicit_reason)

    # De-duplicate while preserving order
    seen = set()
    unique = []
    for r in reasons:
        if r not in seen:
            seen.add(r)
            unique.append(r)
    return unique


def normalize_text(text):
    """Normalize text for fuzzy duplicate comparison."""
    if not text:
        return ''
    ascii_text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('ascii')
    return re.sub(r'[^a-z0-9]+', ' ', ascii_text.lower()).strip()


def _recipe_ingredient_set(recipe):
    items = set()
    for ing in recipe.get('ingredients', []):
        name = normalize_text(ing.get('item', ''))
        if name:
            items.add(name)
    return items


def _recipe_directions_text(recipe):
    return normalize_text(' '.join(recipe.get('directions', [])))


def detect_duplicate_groups(recipes):
    """Group likely duplicate recipes using title, ingredient, and direction similarity."""
    n = len(recipes)
    norm_titles = [normalize_text(r.get('title', '')) for r in recipes]
    ing_sets = [_recipe_ingredient_set(r) for r in recipes]
    dir_texts = [_recipe_directions_text(r) for r in recipes]

    parent = list(range(n))

    def find(x):
        while parent[x] != x:
            parent[x] = parent[parent[x]]
            x = parent[x]
        return x

    def union(a, b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[rb] = ra

    pair_metrics = {}
    for i in range(n):
        ta = norm_titles[i]
        if not ta or ta == 'unknown':
            continue
        ia, da = ing_sets[i], dir_texts[i]

        for j in range(i + 1, n):
            tb = norm_titles[j]
            if not tb or tb == 'unknown':
                continue
            ib, db = ing_sets[j], dir_texts[j]

            title_sim = SequenceMatcher(None, ta, tb).ratio()
            ing_union = ia | ib
            ing_sim = (len(ia & ib) / len(ing_union)) if ing_union else 0.0
            dir_sim = (
                SequenceMatcher(None, da, db).ratio()
                if (len(da) >= 40 and len(db) >= 40 and (title_sim >= 0.6 or ing_sim >= 0.5))
                else 0.0
            )

            reason = None
            if title_sim >= 0.98 and (ing_sim >= 0.75 or dir_sim >= 0.85):
                reason = 'exact'
            elif title_sim >= 0.98:
                reason = 'title_match'
            elif title_sim >= 0.88:
                reason = 'similar_title'
            elif len(ia) >= 5 and len(ib) >= 5 and ing_sim >= 0.75 and title_sim >= 0.4:
                reason = 'similar_ingredients'

            if reason:
                union(i, j)
                pair_metrics[(i, j)] = (reason, title_sim, ing_sim, dir_sim)

    clusters = {}
    for idx in range(n):
        clusters.setdefault(find(idx), []).append(idx)

    reason_rank = {
        'exact': 0,
        'title_match': 1,
        'similar_title': 2,
        'similar_ingredients': 3,
    }
    reason_labels = {
        'exact': 'Exact / near-exact match',
        'title_match': 'Same title',
        'similar_title': 'Similar title',
        'similar_ingredients': 'Similar ingredients',
    }

    groups = []
    for members in clusters.values():
        if len(members) < 2:
            continue

        member_set = set(members)
        best_reason = 'similar_ingredients'
        max_title_sim = 0.0
        max_ing_sim = 0.0
        max_dir_sim = 0.0

        for (i, j), (reason, tsim, isim, dsim) in pair_metrics.items():
            if i in member_set and j in member_set:
                if reason_rank[reason] < reason_rank[best_reason]:
                    best_reason = reason
                max_title_sim = max(max_title_sim, tsim)
                max_ing_sim = max(max_ing_sim, isim)
                max_dir_sim = max(max_dir_sim, dsim)

        group_recipes = []
        for idx in sorted(members, key=lambda k: recipes[k]['id']):
            r = recipes[idx]
            group_recipes.append({
                'id': r['id'],
                'filename': r.get('filename', f"{r['id']}.xml"),
                'title': r.get('title') or 'Untitled Recipe',
                'source': r.get('source', ''),
                'date': r.get('date', ''),
                'photo': r.get('photo'),
                'categories': r.get('categories', []),
                'ingredient_count': len(r.get('ingredients', [])),
                'direction_count': len(r.get('directions', [])),
                'has_notes': bool((r.get('notes') or '').strip()),
                'yield': r.get('yield', ''),
            })

        groups.append({
            'id': '|'.join(r['id'] for r in group_recipes),
            'reason': best_reason,
            'label': reason_labels[best_reason],
            'max_title_similarity': round(max_title_sim, 2),
            'max_ingredient_similarity': round(max_ing_sim, 2),
            'max_direction_similarity': round(max_dir_sim, 2),
            'recipes': group_recipes,
        })

    groups.sort(key=lambda g: (
        reason_rank[g['reason']],
        -g['max_title_similarity'],
        -g['max_ingredient_similarity'],
        g['recipes'][0]['title'].lower(),
    ))

    total_duplicate_recipes = sum(len(g['recipes']) for g in groups)
    return {
        'total_groups': len(groups),
        'total_duplicate_recipes': total_duplicate_recipes,
        'extra_copies': total_duplicate_recipes - len(groups),
        'groups': groups,
    }
