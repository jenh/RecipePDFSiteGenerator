#!/usr/bin/env python3
"""
AI Processing Pipeline to convert OCR text to structured RecipeML XML.
Supports Google Gemini (google-genai Interactions API with structured output)
and OpenAI-compatible gateways (e.g. OpenRouter, OpenAI, Ollama, LM Studio).
Handles single- or multi-recipe OCR pages and validates every XML output.
"""

import argparse
import json
import os
import re
import sys
import xml.etree.ElementTree as ET
from datetime import datetime
from pathlib import Path
from typing import List

from dotenv import load_dotenv
from jinja2 import Environment
from pydantic import BaseModel, Field, ValidationError

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.llm_client import (
    DEFAULT_GEMINI_MODEL,
    LLMClient,
    estimate_text_tokens,
    print_cost_estimate,
)
from pipeline.recipe_utils import compute_review_reasons, find_photo_filename, normalize_text, slugify

load_dotenv()


class IngredientItem(BaseModel):
    amount: str = Field(default='', description='Quantity number or fraction as written.')
    unit: str = Field(default='', description='Measurement unit (cup, tsp, oz, etc.).')
    item: str = Field(description='Ingredient name.')
    prep: str = Field(default='', description='Preparation note (chopped, melted, etc.).')


class RecipeItem(BaseModel):
    title: str = Field(description='Recipe name (use "Unknown" only if truly unreadable).')
    description: str = Field(default='', description='Brief description if present.')
    yield_: str = Field(default='', alias='yield', description='Number of servings or yield.')
    preptime: str = Field(default='', description='Preparation time if mentioned.')
    cooktime: str = Field(default='', description='Cooking time if mentioned.')
    categories: List[str] = Field(default_factory=list, description='Category tags for the recipe.')
    ingredients: List[IngredientItem] = Field(default_factory=list, description='Explicitly listed ingredients only. Do NOT fabricate ingredients from prose.')
    directions: List[str] = Field(default_factory=list, description='Ordered preparation steps.')
    notes: str = Field(default='', description='Additional notes, clipped text caveats, or variations.')
    is_fragment: bool = Field(default=False, description='True if this is an incomplete snippet, continuation page, or method-only note rather than a standalone recipe.')
    inferred_ingredients: bool = Field(default=False, description='True if any ingredients were inferred from instruction prose because no explicit ingredient list was present.')
    continuation_of: str = Field(default='', description='If this appears to continue or vary another recipe (e.g. "Trout Meuniere", "Bouillabaisse"), name it here; otherwise empty string.')
    needs_review: bool = Field(default=False, description='True if a human should review this entry (missing title/ingredients/steps, clipped text, uncertain OCR, or suspected fragment).')
    review_reason: str = Field(default='', description='Short reason why human review is recommended, if needs_review is true.')

    model_config = {'populate_by_name': True}


class RecipeExtractionResult(BaseModel):
    recipes: List[RecipeItem] = Field(
        default_factory=list,
        description='All complete or distinct recipes found in the OCR text.',
    )


def create_recipe_extraction_prompt(text):
    """Create the prompt for extracting one or more structured recipes."""
    return f"""You are a recipe parsing expert. Extract ALL complete or distinct recipes from the provided OCR text.

Guidelines:
1. If the input contains multiple `=== PAGE N ===` sections, treat them as related pages of the same recipe sequence:
   - If page 2 continues page 1 (e.g., ingredients on page 1, directions on page 2, or missing title on page 2), MERGE them into ONE complete recipe.
   - If two pages are duplicate photographs of the exact same recipe, merge/deduplicate into ONE clean recipe keeping the most complete text.
2. If a page contains multiple distinct recipes, include ALL of them as separate entries in `recipes`.
3. Ignore unrelated fragments (ads, magazine bios) or note them briefly in `notes`.
4. Copy-editing & polish (keep the family's voice, meaning, and exact quantities unchanged!):
   - Use clean Title Case for recipe titles (e.g. "Chocolate Cheesecake", "Trout Meuniere", "Cracklin' Cornbread").
   - Fix obvious OCR typos and spelling errors (e.g. "Cheescake" -> "Cheesecake", "Pot- Salad" -> "Potato Salad", "bbcue" -> "barbecue sauce", "Marquery" -> "Marguery").
   - Standardize common measurement abbreviations in `unit` (`tbsp`, `tsp`, `cup`, `oz`, `lb`, `pkg`, `can`).
   - Use clean sentence capitalization, grammar, and ending punctuation in `description`, `directions`, and `notes`.
5. Extract ingredients with `amount`, `unit`, `item`, and `prep`.
6. CRITICAL — Do NOT fabricate or invent ingredients from instruction prose!
   - If there is NO explicit ingredient list (for example, just a 2-line method note like "dip fish in flour and egg, fry in oil"), keep `ingredients` empty (or only strictly named items with empty amounts), set `inferred_ingredients: true`, `is_fragment: true`, `needs_review: true`, and explain why in `review_reason`.
7. If a snippet is clearly a continuation or partial page (no title, mid-sentence start, "another <dish>", "continued"), set `is_fragment: true`, `continuation_of: "<likely parent recipe name>"`, `needs_review: true`, and explain why in `review_reason`.
8. Mark `needs_review: true` whenever OCR text is clipped, ambiguous, or missing title/ingredients/directions, and never invent missing oven temperatures.
9. If a field is missing, use an empty string "" or empty list [].

OCR text to parse:
{text}
"""


def extract_json_payload(response_text):
    """Strip markdown fences and parse JSON object or array from model output."""
    text = (response_text or '').strip()

    fenced = re.search(r'```(?:json)?\s*([\s\S]*?)\s*```', text)
    if fenced:
        text = fenced.group(1).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        for start_char, end_char in (('{', '}'), ('[', ']')):
            start = text.find(start_char)
            end = text.rfind(end_char)
            if start != -1 and end > start:
                return json.loads(text[start:end + 1])
        raise


def normalize_recipes_response(parsed):
    """Normalize model output (dict, list, or {recipes: [...]}) into a list of dicts."""
    if isinstance(parsed, dict):
        if 'recipes' in parsed and isinstance(parsed['recipes'], list):
            return [r for r in parsed['recipes'] if isinstance(r, dict)]
        return [parsed]
    if isinstance(parsed, list):
        return [r for r in parsed if isinstance(r, dict)]
    return []


def parse_recipe_text(text, llm_client):
    """Use the configured LLM provider to parse OCR text into recipe dicts."""
    try:
        prompt = create_recipe_extraction_prompt(text)
        schema = RecipeExtractionResult.model_json_schema()
        raw_output = llm_client.generate_structured_json(
            prompt,
            json_schema=schema,
            schema_name='recipe_extraction_result',
        )
        if not raw_output:
            print("No response from LLM")
            return []

        # Prefer strict Pydantic validation first
        try:
            validated = RecipeExtractionResult.model_validate_json(raw_output)
            return [r.model_dump(by_alias=True) for r in validated.recipes]
        except ValidationError:
            parsed = extract_json_payload(raw_output)
            recipes = normalize_recipes_response(parsed)
            if not recipes:
                print("Warning: Model returned JSON with no recipe objects")
            return recipes

    except json.JSONDecodeError as e:
        print(f"JSON parsing error: {e}")
        return []
    except Exception as e:
        print(f"Error parsing recipe text: {e}")
        return []


def validate_recipe_data(data):
    """Validate and clean a single recipe dict."""
    if not isinstance(data, dict):
        return None

    field_caps = {
        'title': 120,
        'yield': 100,
        'preptime': 80,
        'cooktime': 80,
        'source': 120,
        'continuation_of': 120,
        'review_reason': 250,
        'description': 1200,
        'notes': 2000,
    }
    runaway_hit = False
    for field, cap in field_caps.items():
        val = data.get(field)
        text = str(val).strip() if val is not None else ''
        if len(text) > cap:
            runaway_hit = True
            print(f"Warning: Truncated runaway '{field}' ({len(text)} chars -> {cap}) for '{data.get('title', '?')}'")
            # Short metadata fields that hit a repetition loop are safer cleared than chopped mid-sentence
            text = '' if field in ('yield', 'preptime', 'cooktime') else text[:cap].rsplit(' ', 1)[0].strip() + '…'
        data[field] = text

    if runaway_hit:
        data['needs_review'] = True
        if not data['review_reason']:
            data['review_reason'] = 'Truncated runaway/repetitive LLM output — please review'

    for flag in ('is_fragment', 'inferred_ingredients', 'needs_review'):
        data[flag] = bool(data.get(flag))

    if not data['title']:
        print("Warning: Missing required field 'title'")
        data['title'] = 'Unknown'

    categories = data.get('categories')
    if not isinstance(categories, list):
        data['categories'] = []
    else:
        data['categories'] = [str(c).strip() for c in categories if c and str(c).strip()]

    ingredients = data.get('ingredients')
    if not isinstance(ingredients, list):
        ingredients = []

    cleaned_ingredients = []
    for ingredient in ingredients:
        if isinstance(ingredient, dict):
            cleaned_ingredients.append({
                'amount': str(ingredient.get('amount', '') or '').strip(),
                'unit': str(ingredient.get('unit', '') or '').strip(),
                'item': str(ingredient.get('item', '') or '').strip(),
                'prep': str(ingredient.get('prep', '') or '').strip(),
            })
        elif ingredient is not None and str(ingredient).strip():
            cleaned_ingredients.append({
                'item': str(ingredient).strip(),
                'amount': '',
                'unit': '',
                'prep': '',
            })
    data['ingredients'] = cleaned_ingredients

    directions = data.get('directions')
    if isinstance(directions, str):
        directions = [directions] if directions.strip() else []
    elif not isinstance(directions, list):
        directions = []
    data['directions'] = [str(step).strip() for step in directions if step and str(step).strip()]

    # Automatically flag incomplete, Unknown, or continuation entries for human review
    reasons = compute_review_reasons(data)
    if reasons:
        data['needs_review'] = True
        if not data['review_reason']:
            data['review_reason'] = '; '.join(reasons)

    return data


def generate_xml(recipe_data, template_path):
    """Generate validated, XML-escaped RecipeML XML from structured data."""
    try:
        template_content = Path(template_path).read_text(encoding='utf-8')
        env = Environment(autoescape=True)
        template = env.from_string(template_content)

        render_data = dict(recipe_data)
        if not render_data.get('date'):
            render_data['date'] = datetime.now().strftime('%Y-%m-%d')
        if not render_data.get('source'):
            render_data['source'] = 'Family Recipe'

        xml_content = template.render(**render_data)
        ET.fromstring(xml_content)
        return xml_content
    except Exception as e:
        print(f"Error generating valid XML: {e}")
        return None


def build_output_paths(stem, recipes, output_dir):
    """Return output XML paths (single -> stem.xml, multiple -> stem_<slug>.xml)."""
    output_dir = Path(output_dir)
    if len(recipes) == 1:
        return [output_dir / f"{stem}.xml"]

    paths = []
    used_names = set()
    for index, recipe in enumerate(recipes, 1):
        slug = slugify(recipe.get('title', f'recipe_{index}'))
        candidate_name = f"{stem}_{slug}.xml"
        counter = 2
        while candidate_name in used_names:
            candidate_name = f"{stem}_{slug}_{counter}.xml"
            counter += 1
        used_names.add(candidate_name)
        paths.append(output_dir / candidate_name)
    return paths


_SEQUENCE_SUFFIX_RE = re.compile(r'^(?P<base>.+?)(?:[-_ ](?P<sep>[a-e1-9])|(?P<num>[2-9]))$', re.IGNORECASE)


def _sequence_key(stem):
    """Return (normalized_base, sort_token) for multi-page filenames like foo-a / foo-b / foo2."""
    m = _SEQUENCE_SUFFIX_RE.match(stem)
    if not m:
        return None
    base = m.group('base').strip(' -_')
    # Avoid grouping camera numbers like IMG_6141 / IMG_6142 (base ends with digits or is just "IMG")
    if not base or base.upper() == 'IMG' or base[-1].isdigit():
        return None
    token = (m.group('sep') or m.group('num') or '').lower()
    return (base.lower(), token)


def group_ocr_files(ocr_files, enable_grouping=True):
    """Group multi-page OCR files (e.g. foo-a + foo-b, foo + foo2) before calling the LLM."""
    files = sorted(Path(f) for f in ocr_files)
    if not enable_grouping or len(files) <= 1:
        return [[f] for f in files]

    by_stem_lower = {f.stem.lower(): f for f in files}
    buckets = {}
    assigned = set()

    # Pass 1: find files with explicit continuation suffix (-a/-b, -1/-2, foo2)
    for f in files:
        key = _sequence_key(f.stem)
        if not key:
            continue
        base_l, token = key
        # Only group if either the unsuffixed base exists OR another sibling shares the same base
        buckets.setdefault(base_l, []).append((token, f))

    groups = []
    for base_l, members in sorted(buckets.items()):
        base_file = by_stem_lower.get(base_l)
        if base_file is None and len(members) < 2:
            continue
        ordered = []
        if base_file is not None:
            ordered.append(base_file)
            assigned.add(base_file)
        for _, member_file in sorted(members, key=lambda x: x[0]):
            if member_file not in assigned:
                ordered.append(member_file)
                assigned.add(member_file)
        if ordered:
            groups.append(ordered)

    # Pass 2: add all ungrouped single files
    for f in files:
        if f not in assigned:
            groups.append([f])

    groups.sort(key=lambda g: g[0].name.lower())
    return groups


def _read_ocr_body(ocr_file_path):
    content = Path(ocr_file_path).read_text(encoding='utf-8')
    return '\n'.join(line for line in content.split('\n') if not line.startswith('#')).strip()


def process_ocr_group(ocr_file_paths, output_dir, llm_client, template_path, archive_secondary=False):
    """Process one or more related OCR text files into validated RecipeML XML file(s)."""
    try:
        paths = [Path(p) for p in ocr_file_paths]
        output_dir = Path(output_dir)
        output_dir.mkdir(parents=True, exist_ok=True)

        if len(paths) == 1:
            recipe_text = _read_ocr_body(paths[0])
            label = paths[0].name
        else:
            sections = []
            for idx, p in enumerate(paths, 1):
                body = _read_ocr_body(p)
                if body:
                    sections.append(f"=== PAGE {idx}: {p.name} ===\n{body}")
            recipe_text = '\n\n'.join(sections).strip()
            label = ' + '.join(p.name for p in paths)

        if not recipe_text:
            print(f"No recipe text found in {label}")
            return None

        print(f"Processing: {label}" + (f" ({len(paths)} paired pages)" if len(paths) > 1 else ''))

        raw_recipes = parse_recipe_text(recipe_text, llm_client)
        if not raw_recipes:
            print(f"Failed to parse recipe(s) from {label}")
            return None

        cleaned_recipes = [r for r in (validate_recipe_data(item) for item in raw_recipes) if r]
        if not cleaned_recipes:
            print(f"No valid recipes extracted from {label}")
            return None

        # Guardrail against runaway LLM repetition loops (e.g. 102x Hollandaise)
        deduped = []
        seen_titles = set()
        for item in cleaned_recipes:
            key = (normalize_text(item.get('title', '')), len(item.get('ingredients', [])))
            if key in seen_titles and key[0] not in ('', 'unknown'):
                continue
            seen_titles.add(key)
            deduped.append(item)
        if len(deduped) < len(cleaned_recipes):
            print(f"  ↳ Dropped {len(cleaned_recipes) - len(deduped)} duplicate recipe object(s) from runaway response")
        if len(deduped) > 10:
            print(f"  ↳ Warning: model returned {len(deduped)} recipes from one group — capping at 10 and flagging for review")
            deduped = deduped[:10]
            for item in deduped:
                item['needs_review'] = True
                item['review_reason'] = 'Model returned >10 recipes in one call (possible loop)'
        cleaned_recipes = deduped

        primary_stem = paths[0].stem
        source_photo = find_photo_filename(primary_stem)
        is_multi_recipe = len(cleaned_recipes) > 1
        output_paths = build_output_paths(primary_stem, cleaned_recipes, output_dir)

        generated = []
        for recipe_data, xml_output_path in zip(cleaned_recipes, output_paths):
            if (is_multi_recipe or len(paths) > 1) and source_photo and not recipe_data.get('photo_file'):
                recipe_data['photo_file'] = source_photo

            if len(paths) > 1:
                page_note = f"Combined from multi-page originals: {', '.join(p.name for p in paths)}."
                existing_note = recipe_data.get('notes', '')
                if page_note not in existing_note:
                    recipe_data['notes'] = f"{existing_note} {page_note}".strip()

            xml_content = generate_xml(recipe_data, template_path)
            if not xml_content:
                print(f"Failed to generate XML for '{recipe_data.get('title')}' in {label}")
                continue

            xml_output_path.write_text(xml_content, encoding='utf-8')
            review_tag = ' [NEEDS REVIEW]' if recipe_data.get('needs_review') else ''
            print(f"✓ Generated XML: {xml_output_path}{review_tag}")
            generated.append({
                'xml_file': str(xml_output_path),
                'recipe_data': recipe_data,
            })

        if not generated:
            return None

        # When multiple pages are merged into primary_stem, archive stale secondary XMLs
        # (e.g. old Trout Meuniere-b.xml or Bouillabaise Marseillaise-b.xml) so they don't linger.
        if archive_secondary and len(paths) > 1:
            import shutil
            stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
            backup_dir = PROJECT_ROOT / 'backups' / f'merged_pages_{stamp}'
            for secondary in paths[1:]:
                for stale_xml in list(output_dir.glob(f"{secondary.stem}.xml")) + list(output_dir.glob(f"{secondary.stem}_*.xml")):
                    if stale_xml.exists() and stale_xml not in [Path(g['xml_file']) for g in generated]:
                        backup_dir.mkdir(parents=True, exist_ok=True)
                        shutil.move(str(stale_xml), str(backup_dir / stale_xml.name))
                        print(f"  ↳ Archived merged page XML: {stale_xml.name} -> {backup_dir.name}/")

        return {
            'ocr_files': [str(p) for p in paths],
            'recipe_count': len(generated),
            'needs_review_count': sum(1 for item in generated if item['recipe_data'].get('needs_review')),
            'xml_files': [item['xml_file'] for item in generated],
            'recipes': generated,
        }

    except Exception as e:
        print(f"Error processing {ocr_file_paths}: {e}")
        return None


def process_ocr_file(ocr_file_path, output_dir, llm_client, template_path):
    """Backwards-compatible single-file wrapper around process_ocr_group."""
    return process_ocr_group([ocr_file_path], output_dir, llm_client, template_path)


def has_existing_xml(stem, output_dir):
    """Check whether single or multi-recipe XML output already exists for an OCR stem."""
    output_dir = Path(output_dir)
    if (output_dir / f"{stem}.xml").exists():
        return True
    return any(output_dir.glob(f"{stem}_*.xml"))


def process_all_ocr_files(ocr_dir, output_dir, template_path, llm_client, force=False, enable_grouping=True):
    """Process all OCR text files to XML (groups multi-page sequences, skips existing unless --force)."""
    ocr_dir = Path(ocr_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    ocr_files = sorted(f for f in ocr_dir.glob('*.txt') if f.name != 'processing_summary.txt')
    if not ocr_files:
        print(f"No OCR text files found in {ocr_dir}")
        return []

    groups = group_ocr_files(ocr_files, enable_grouping=enable_grouping)

    if not force:
        pending = [
            g for g in groups
            if not any(has_existing_xml(p.stem, output_dir) for p in g)
        ]
        skipped = len(groups) - len(pending)
        if skipped:
            print(f"Skipping {skipped} already-converted group(s) (use --force to regenerate).")
        groups = pending

    if not groups:
        print("All OCR files already have XML outputs!")
        return []

    paired_count = sum(1 for g in groups if len(g) > 1)
    print(f"Found {len(groups)} OCR group(s) to process ({paired_count} multi-page sequence(s) paired)")
    results = []
    total_recipes = 0
    total_review = 0
    for i, group in enumerate(groups, 1):
        print(f"\n[{i}/{len(groups)}] ", end="")
        result = process_ocr_group(group, output_dir, llm_client, template_path, archive_secondary=force)
        if result:
            results.append(result)
            total_recipes += result['recipe_count']
            total_review += result['needs_review_count']

    print("\n\nXML generation complete!")
    print(
        f"Successfully processed: {len(results)}/{len(groups)} group(s) "
        f"-> {total_recipes} recipe(s) ({total_review} flagged for review)"
    )

    summary_path = output_dir / 'xml_generation_summary.json'
    summary_path.write_text(
        json.dumps({
            'provider': llm_client.describe(),
            'total_groups': len(groups),
            'successful_groups': len(results),
            'total_recipes_generated': total_recipes,
            'needs_review_count': total_review,
            'results': results,
            'timestamp': datetime.now().isoformat(),
        }, indent=2),
        encoding='utf-8',
    )
    return results


def main():
    parser = argparse.ArgumentParser(
        description='Convert OCR text to RecipeML XML using Gemini or OpenAI-compatible gateways'
    )
    parser.add_argument('--ocr-dir', default='data/ocr_output', help='INPUT: Directory containing OCR text files')
    parser.add_argument('--output-dir', default='data/xml', help='OUTPUT: Directory for generated XML files')
    parser.add_argument('--template', default='templates/xml/recipeml_template.xml', help='XML template file')
    parser.add_argument('--single', help='Process a single OCR file (full path to .txt file)')
    parser.add_argument('--force', action='store_true', help='Regenerate XML even if output files already exist')
    parser.add_argument('--provider', help='LLM provider: gemini (default), openai, or openrouter')
    parser.add_argument('--model', help='Model name override (e.g. gemini-4-hydrogen, gemini-3.5-flash-lite)')
    parser.add_argument('--base-url', help='Base URL for OpenAI-compatible gateway (e.g. https://openrouter.ai/api/v1)')
    parser.add_argument('--thinking-level', choices=['low', 'medium', 'high', 'xhigh'], help='Gemini thinking level (default: low for speed)')
    parser.add_argument('--timeout', type=int, help='Request timeout in seconds (default: 90)')
    parser.add_argument('-v', '--verbose', action='store_true', help='Print detailed request/response debug info')
    parser.add_argument('--estimate-cost', action='store_true', help='Estimate tokens and USD cost without making API calls')
    parser.add_argument('--input-price', type=float, help='Override input price per 1M tokens (USD) for --estimate-cost')
    parser.add_argument('--output-price', type=float, help='Override output price per 1M tokens (USD) for --estimate-cost')
    parser.add_argument('--no-group', action='store_true', help='Disable auto-pairing of multi-page OCR sequences (-a/-b, -1/-2, foo2)')

    args = parser.parse_args()

    if args.estimate_cost:
        output_dir = Path(args.output_dir)
        if args.single:
            target_files = [Path(args.single)]
        else:
            ocr_dir = Path(args.ocr_dir)
            all_files = sorted(f for f in ocr_dir.glob('*.txt') if f.name != 'processing_summary.txt')
            groups = group_ocr_files(all_files, enable_grouping=not args.no_group)
            target_groups = groups if args.force else [
                g for g in groups if not any(has_existing_xml(p.stem, output_dir) for p in g)
            ]
        schema_tokens = estimate_text_tokens(json.dumps(RecipeExtractionResult.model_json_schema()))
        estimates = []
        if args.single:
            target_groups = [[Path(args.single)]]
        for g in target_groups:
            body = '\n\n'.join(_read_ocr_body(p) for p in g).strip()
            in_tok = estimate_text_tokens(create_recipe_extraction_prompt(body)) + schema_tokens
            out_tok = max(450, int(estimate_text_tokens(body) * 1.8) + 250)
            name = ' + '.join(p.name for p in g)
            estimates.append((name, in_tok, out_tok))
        model_label = args.model or os.getenv('OPENAI_MODEL') if (args.provider or '').lower() in ('openai', 'openrouter', 'openai-compat') else (args.model or os.getenv('GEMINI_MODEL') or DEFAULT_GEMINI_MODEL)
        print_cost_estimate(
            task_label='OCR Text → RecipeML XML',
            model=model_label,
            file_estimates=estimates,
            input_price=args.input_price,
            output_price=args.output_price,
            extra_note='Includes JSON schema tokens and scales output estimate for multi-recipe pages.',
        )
        return

    template_path = Path(args.template)
    if not template_path.exists():
        print(f"Error: Template file not found: {template_path}")
        sys.exit(1)

    try:
        llm_client = LLMClient(
            provider=args.provider,
            model=args.model,
            base_url=args.base_url,
            thinking_level=args.thinking_level,
            timeout=args.timeout,
            verbose=args.verbose,
        )
    except Exception as e:
        print(f"Configuration error: {e}")
        sys.exit(1)

    print(f"Using LLM: {llm_client.describe()}")

    if args.single:
        result = process_ocr_file(args.single, args.output_dir, llm_client, template_path)
        if result:
            print(f"\nGenerated {result['recipe_count']} XML file(s):")
            for xml_file in result['xml_files']:
                print(f"  - {xml_file}")
    else:
        process_all_ocr_files(
            args.ocr_dir,
            args.output_dir,
            template_path,
            llm_client,
            force=args.force,
            enable_grouping=not args.no_group,
        )


if __name__ == "__main__":
    main()
