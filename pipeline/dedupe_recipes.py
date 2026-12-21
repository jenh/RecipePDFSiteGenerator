#!/usr/bin/env python3
"""
Safe backend recipe deduplicator.
Scans data/xml/ using the same duplicate detector as the web UI, keeps the
richest/most complete recipe in each cluster, and archives redundant copies
into backups/duplicates_<timestamp>/ (never permanently deletes them).

Defaults to --dry-run; pass --apply to actually move duplicate XML files.
"""

import argparse
import shutil
import sys
from datetime import datetime
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.recipe_utils import (
    detect_duplicate_groups,
    find_photo_filename,
    parse_recipeml,
)


def completeness_score(recipe_summary):
    """Higher tuple = better copy to keep."""
    return (
        recipe_summary['ingredient_count'] + recipe_summary['direction_count'],
        int(recipe_summary['direction_count'] > 0),
        int(recipe_summary['has_notes']),
        int(bool(recipe_summary['photo'])),
        int(bool((recipe_summary['yield'] or '').strip())),
        len(recipe_summary.get('categories', [])),
        -len(recipe_summary.get('filename', '')),
    )


def main():
    parser = argparse.ArgumentParser(description='Deduplicate RecipeML XML files safely')
    parser.add_argument('--xml-dir', default='data/xml', help='Directory containing RecipeML XML files')
    parser.add_argument(
        '--mode',
        choices=['exact', 'all'],
        default='exact',
        help="'exact' removes only exact/near-exact duplicates (default); 'all' removes all flagged groups",
    )
    parser.add_argument('--apply', action='store_true', help='Move redundant XMLs to backups/duplicates_<timestamp>/')
    args = parser.parse_args()

    xml_dir = Path(args.xml_dir)
    if not xml_dir.exists():
        print(f"XML directory not found: {xml_dir}")
        sys.exit(1)

    recipes = []
    for xml_file in sorted(xml_dir.glob('*.xml')):
        recipe = parse_recipeml(xml_file)
        if recipe:
            recipe['id'] = xml_file.stem
            recipe['filename'] = xml_file.name
            photo_name = find_photo_filename(xml_file.stem, recipe=recipe)
            if photo_name:
                recipe['photo'] = f"/photos/{photo_name}"
            recipes.append(recipe)

    result = detect_duplicate_groups(recipes)
    groups = result['groups']
    if args.mode == 'exact':
        groups = [g for g in groups if g['reason'] == 'exact']

    if not groups:
        print(f"No duplicate groups matched mode='{args.mode}'. Nothing to do!")
        return

    moves = []
    print(f"Found {len(groups)} duplicate group(s) (mode='{args.mode}'):\n")
    for group in groups:
        ranked = sorted(group['recipes'], key=completeness_score, reverse=True)
        keeper = ranked[0]
        extras = ranked[1:]
        print(f"[{group['label']}] t={group['max_title_similarity']:.2f} i={group['max_ingredient_similarity']:.2f} d={group['max_direction_similarity']:.2f}")
        print(f"  KEEP: {keeper['filename']} ({keeper['ingredient_count']} ing, {keeper['direction_count']} steps, notes={'yes' if keeper['has_notes'] else 'no'})")
        for extra in extras:
            print(f"  MOVE: {extra['filename']} ({extra['ingredient_count']} ing, {extra['direction_count']} steps, notes={'yes' if extra['has_notes'] else 'no'})")
            moves.append(xml_dir / extra['filename'])
        print()

    if not args.apply:
        print(f"Dry run complete — {len(moves)} file(s) would be archived. Re-run with --apply to move them.")
        return

    stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    backup_dir = PROJECT_ROOT / 'backups' / f'duplicates_{stamp}'
    backup_dir.mkdir(parents=True, exist_ok=True)
    for src in moves:
        if src.exists():
            shutil.move(str(src), str(backup_dir / src.name))
    print(f"✓ Archived {len(moves)} duplicate XML file(s) to {backup_dir}")


if __name__ == '__main__':
    main()
