#!/usr/bin/env python3
"""
Flask backend for Granny's Recipes web interface
Provides API for CRUD operations on RecipeML files
"""

import os
import json
import sys
from pathlib import Path
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS

# Ensure project root is importable when run directly
PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.recipe_utils import (
    detect_duplicate_groups,
    find_photo_filename,
    parse_recipeml,
    sanitize_filename,
    save_recipeml,
)

app = Flask(__name__)
CORS(app)

# Configuration - paths relative to project root
FRONTEND_DIR = PROJECT_ROOT / 'web' / 'frontend'
XML_DIR = PROJECT_ROOT / 'data' / 'xml'
PHOTOS_DIR = PROJECT_ROOT / 'data' / 'processed'
ORIGINALS_DIR = PROJECT_ROOT / 'photos'
OCR_DIR = PROJECT_ROOT / 'data' / 'ocr_output'

def safe_child_path(base_dir, name, suffix=''):
    """Resolve name inside base_dir and reject path traversal."""
    safe_name = sanitize_filename(name)
    if not safe_name or safe_name in ('.', '..'):
        return None
    base_resolved = base_dir.resolve()
    target = (base_resolved / f"{safe_name}{suffix}").resolve()
    if target.parent != base_resolved:
        return None
    return target

@app.route('/')
def serve_frontend_index():
    """Serve the web interface so http://localhost:5001 works out of the box"""
    response = send_from_directory(FRONTEND_DIR, 'index.html')
    response.headers['Cache-Control'] = 'no-store'
    return response

@app.route('/<path:filename>')
def serve_frontend_asset(filename):
    """Serve frontend static assets (e.g. app.js) without interfering with /api/ routes"""
    if filename.startswith('api/'):
        return jsonify({'error': 'Not found'}), 404
    asset_path = FRONTEND_DIR / filename
    if asset_path.is_file():
        response = send_from_directory(FRONTEND_DIR, filename)
        response.headers['Cache-Control'] = 'no-store'
        return response
    return jsonify({'error': 'Not found'}), 404

def find_photo_url(recipe_id, recipe=None):
    """Find the API photo URL for a recipe, checking explicit <photo> first"""
    filename = find_photo_filename(
        recipe_id,
        recipe=recipe,
        processed_dir=PHOTOS_DIR,
        originals_dir=ORIGINALS_DIR,
    )
    return f"/photos/{filename}" if filename else None

@app.route('/api/recipes', methods=['GET'])
def get_recipes():
    """Get list of all recipes"""
    try:
        recipes = []
        xml_files = sorted(XML_DIR.glob('*.xml'))

        for xml_file in xml_files:
            if xml_file.name == 'xml_generation_summary.json':
                continue

            recipe = parse_recipeml(xml_file)
            if recipe:
                recipe['id'] = xml_file.stem
                recipe['filename'] = xml_file.name
                photo_url = find_photo_url(xml_file.stem, recipe)
                if photo_url:
                    recipe['photo'] = photo_url

                recipes.append(recipe)

        return jsonify(recipes)

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/recipes/<recipe_id>', methods=['GET'])
def get_recipe(recipe_id):
    """Get a single recipe by ID"""
    try:
        xml_path = safe_child_path(XML_DIR, recipe_id, '.xml')
        if not xml_path or not xml_path.exists():
            return jsonify({'error': 'Recipe not found'}), 404

        recipe = parse_recipeml(xml_path)
        if recipe:
            recipe['id'] = xml_path.stem
            recipe['filename'] = xml_path.name
            photo_url = find_photo_url(xml_path.stem, recipe)
            if photo_url:
                recipe['photo'] = photo_url

            return jsonify(recipe)
        else:
            return jsonify({'error': 'Failed to parse recipe'}), 500

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/recipes/<recipe_id>', methods=['PUT'])
def update_recipe(recipe_id):
    """Update a recipe"""
    try:
        xml_path = safe_child_path(XML_DIR, recipe_id, '.xml')
        if not xml_path:
            return jsonify({'error': 'Invalid recipe ID'}), 400
        recipe_data = request.json
        if not isinstance(recipe_data, dict):
            return jsonify({'error': 'Invalid recipe payload'}), 400

        if save_recipeml(recipe_data, xml_path):
            return jsonify({'message': 'Recipe updated successfully'})
        else:
            return jsonify({'error': 'Failed to save recipe'}), 500

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/duplicates', methods=['GET'])
def get_duplicates():
    """Detect potential duplicate recipes across the collection"""
    try:
        recipes = []
        for xml_file in sorted(XML_DIR.glob('*.xml')):
            recipe = parse_recipeml(xml_file)
            if recipe:
                recipe['id'] = xml_file.stem
                recipe['filename'] = xml_file.name
                photo_url = find_photo_url(xml_file.stem, recipe)
                if photo_url:
                    recipe['photo'] = photo_url
                recipes.append(recipe)

        return jsonify(detect_duplicate_groups(recipes))
    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/recipes/<recipe_id>', methods=['DELETE'])
def delete_recipe(recipe_id):
    """Delete a recipe"""
    try:
        xml_path = safe_child_path(XML_DIR, recipe_id, '.xml')
        if not xml_path:
            return jsonify({'error': 'Invalid recipe ID'}), 400
        if xml_path.exists():
            xml_path.unlink()
            return jsonify({'message': 'Recipe deleted successfully'})
        else:
            return jsonify({'error': 'Recipe not found'}), 404

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/photos/<filename>')
def get_photo(filename):
    """Serve recipe photos from processed or original directories"""
    try:
        safe_name = sanitize_filename(filename)
        if not safe_name:
            return jsonify({'error': 'Photo not found'}), 404

        # Try processed photos first
        processed_path = safe_child_path(PHOTOS_DIR, safe_name)
        if processed_path and processed_path.exists():
            return send_from_directory(PHOTOS_DIR, safe_name)

        # Try original photos
        original_path = safe_child_path(ORIGINALS_DIR, safe_name)
        if original_path and original_path.exists():
            return send_from_directory(ORIGINALS_DIR, safe_name)

        return jsonify({'error': 'Photo not found'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 404

@app.route('/api/ocr/<recipe_id>')
def get_ocr_text(recipe_id):
    """Get original OCR text for a recipe"""
    try:
        ocr_path = safe_child_path(OCR_DIR, recipe_id, '.txt')
        if not ocr_path or not ocr_path.exists():
            return jsonify({'error': 'OCR text not found'}), 404
        with open(ocr_path, 'r', encoding='utf-8') as f:
            content = f.read()
        return jsonify({'text': content})

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/export/website', methods=['POST'])
def export_website():
    """Trigger website export"""
    try:
        import subprocess

        # Run the website export script using sys.executable (current Python)
        import sys
        result = subprocess.run([
            sys.executable, 'pipeline/export_website.py',
            '--output', 'exports/website'
        ], capture_output=True, text=True, cwd=Path(__file__).parent.parent.parent)

        if result.returncode == 0:
            return jsonify({
                'success': True,
                'message': 'Website exported successfully!',
                'output_dir': 'exports/website',
                'details': result.stdout
            })
        else:
            return jsonify({
                'success': False,
                'error': 'Website export failed',
                'details': result.stderr
            }), 500

    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Export failed: {str(e)}'
        }), 500

@app.route('/api/export/book', methods=['POST'])
def export_book():
    """Trigger book export"""
    try:
        import subprocess
        import sys
        import time

        project_root = Path(__file__).parent.parent.parent
        book_dir = project_root / 'exports' / 'book'
        pdf_path = book_dir / 'cookbook.pdf'
        tex_path = book_dir / 'cookbook.tex'
        started_at = time.time() - 1

        # Run the book export script using sys.executable (current Python)
        result = subprocess.run([
            sys.executable, 'pipeline/export_book.py',
            '--output', 'exports/book'
        ], capture_output=True, text=True, cwd=project_root)

        if result.returncode == 0:
            pdf_ready = pdf_path.exists()
            pdf_updated = pdf_ready and pdf_path.stat().st_mtime >= started_at
            tex_ready = tex_path.exists()

            if pdf_updated:
                return jsonify({
                    'success': True,
                    'message': 'Cookbook PDF generated successfully!',
                    'output_dir': 'exports/book',
                    'format': 'pdf',
                    'pdf_updated': True,
                    'filename': 'GrannysRecipes-Cookbook.pdf',
                    'size_bytes': pdf_path.stat().st_size,
                    'download_url': '/export/book/download',
                    'tex_download_url': '/export/book/download?format=tex' if tex_ready else None,
                    'details': result.stdout
                })
            elif tex_ready:
                return jsonify({
                    'success': True,
                    'message': 'LaTeX source generated (PDF did not finish updating — downloading .tex source).',
                    'output_dir': 'exports/book',
                    'format': 'tex',
                    'pdf_updated': False,
                    'filename': 'cookbook.tex',
                    'size_bytes': tex_path.stat().st_size,
                    'download_url': '/export/book/download?format=tex',
                    'tex_download_url': '/export/book/download?format=tex',
                    'details': result.stdout
                })
            else:
                return jsonify({
                    'success': False,
                    'error': 'Book export finished but no output file was found',
                    'details': result.stdout
                }), 500
        else:
            return jsonify({
                'success': False,
                'error': 'Book export failed',
                'details': result.stderr
            }), 500

    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'Export failed: {str(e)}'
        }), 500

@app.route('/api/export/book/download', methods=['GET'])
def download_book():
    """Download the exported cookbook PDF (or LaTeX source with ?format=tex)"""
    try:
        project_root = Path(__file__).parent.parent.parent
        book_dir = project_root / 'exports' / 'book'
        fmt = request.args.get('format', 'pdf').lower()

        if fmt == 'tex':
            target = book_dir / 'cookbook.tex'
            download_name = 'cookbook.tex'
            mimetype = 'application/x-tex'
        else:
            target = book_dir / 'cookbook.pdf'
            download_name = 'GrannysRecipes-Cookbook.pdf'
            mimetype = 'application/pdf'

        if not target.exists():
            return jsonify({'error': f'{target.name} not found. Run Export Book first.'}), 404

        return send_from_directory(
            book_dir,
            target.name,
            as_attachment=True,
            download_name=download_name,
            mimetype=mimetype,
        )
    except Exception as e:
        return jsonify({'error': f'Download failed: {str(e)}'}), 500


@app.route('/api/export/epub', methods=['POST'])
def export_epub():
    """Trigger EPUB e-book export (skips fragments/stubs for a clean reader experience)"""
    try:
        import subprocess
        import sys

        project_root = Path(__file__).parent.parent.parent
        epub_dir = project_root / 'exports' / 'epub'
        epub_path = epub_dir / 'cookbook.epub'

        result = subprocess.run([
            sys.executable, 'pipeline/export_epub.py',
            '--output', 'exports/epub',
            '--skip-fragments',
        ], capture_output=True, text=True, cwd=project_root)

        if result.returncode == 0 and epub_path.exists():
            return jsonify({
                'success': True,
                'message': 'Cookbook EPUB generated successfully!',
                'output_dir': 'exports/epub',
                'format': 'epub',
                'filename': 'GrannysRecipes-Cookbook.epub',
                'size_bytes': epub_path.stat().st_size,
                'download_url': '/export/epub/download',
                'details': result.stdout,
            })
        return jsonify({
            'success': False,
            'error': 'EPUB export failed',
            'details': result.stderr or result.stdout,
        }), 500
    except Exception as e:
        return jsonify({
            'success': False,
            'error': f'EPUB export failed: {str(e)}',
        }), 500


@app.route('/api/export/epub/download', methods=['GET'])
def download_epub():
    """Download the exported cookbook EPUB"""
    try:
        project_root = Path(__file__).parent.parent.parent
        epub_dir = project_root / 'exports' / 'epub'
        target = epub_dir / 'cookbook.epub'

        if not target.exists():
            return jsonify({'error': 'cookbook.epub not found. Run Export EPUB first.'}), 404

        return send_from_directory(
            epub_dir,
            target.name,
            as_attachment=True,
            download_name='GrannysRecipes-Cookbook.epub',
            mimetype='application/epub+zip',
        )
    except Exception as e:
        return jsonify({'error': f'Download failed: {str(e)}'}), 500

if __name__ == '__main__':
    # Ensure directories exist
    XML_DIR.mkdir(parents=True, exist_ok=True)
    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
    ORIGINALS_DIR.mkdir(parents=True, exist_ok=True)
    OCR_DIR.mkdir(parents=True, exist_ok=True)

    app.run(debug=True, port=5001)