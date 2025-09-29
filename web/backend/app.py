#!/usr/bin/env python3
"""
Flask backend for Granny's Recipes web interface
Provides API for CRUD operations on RecipeML files
"""

import os
import json
from pathlib import Path
from datetime import datetime
from flask import Flask, request, jsonify, send_from_directory
from flask_cors import CORS
from lxml import etree
import xml.etree.ElementTree as ET

app = Flask(__name__)
CORS(app)

# Configuration - paths relative to project root
XML_DIR = Path(__file__).parent.parent.parent / 'data' / 'xml'
PHOTOS_DIR = Path(__file__).parent.parent.parent / 'data' / 'processed'
ORIGINALS_DIR = Path(__file__).parent.parent.parent / 'photos'
OCR_DIR = Path(__file__).parent.parent.parent / 'data' / 'ocr_output'

def parse_recipeml(xml_path):
    """Parse RecipeML XML file to JSON"""
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()

        # Extract recipe data
        recipe = {}

        # Head section
        head = root.find('.//head')
        if head is not None:
            recipe['title'] = head.findtext('title', '')
            recipe['source'] = head.findtext('source', '')
            recipe['date'] = head.findtext('date', '')
            recipe['description'] = head.findtext('description', '')
            recipe['yield'] = head.findtext('yield', '')
            recipe['preptime'] = head.findtext('preptime', '')
            recipe['cooktime'] = head.findtext('cooktime', '')

            # Categories
            categories = head.find('categories')
            recipe['categories'] = []
            if categories is not None:
                recipe['categories'] = [cat.text for cat in categories.findall('cat')]

        # Ingredients
        ingredients_elem = root.find('.//ingredients')
        recipe['ingredients'] = []
        if ingredients_elem is not None:
            for ing in ingredients_elem.findall('ing'):
                ingredient = {'item': '', 'amount': '', 'unit': '', 'prep': ''}

                # Amount and unit
                amt = ing.find('amt')
                if amt is not None:
                    qty = amt.find('qty')
                    unit = amt.find('unit')
                    if qty is not None:
                        ingredient['amount'] = qty.text or ''
                    if unit is not None:
                        ingredient['unit'] = unit.text or ''

                # Item and prep
                item = ing.find('item')
                if item is not None:
                    ingredient['item'] = item.text or ''

                prep = ing.find('prep')
                if prep is not None:
                    ingredient['prep'] = prep.text or ''

                recipe['ingredients'].append(ingredient)

        # Directions
        directions_elem = root.find('.//directions')
        recipe['directions'] = []
        if directions_elem is not None:
            recipe['directions'] = [step.text for step in directions_elem.findall('step') if step.text]

        # Notes
        note_elem = root.find('.//note')
        recipe['notes'] = note_elem.text if note_elem is not None and note_elem.text else ''

        return recipe

    except Exception as e:
        print(f"Error parsing XML {xml_path}: {e}")
        return None

def save_recipeml(recipe_data, xml_path):
    """Save recipe data to RecipeML XML file"""
    try:
        # Create XML structure
        recipeml = ET.Element('recipeml', version='0.5')
        recipe_elem = ET.SubElement(recipeml, 'recipe')

        # Head section
        head = ET.SubElement(recipe_elem, 'head')
        ET.SubElement(head, 'title').text = recipe_data.get('title', '')
        ET.SubElement(head, 'version').text = '1.0'
        ET.SubElement(head, 'source').text = recipe_data.get('source', 'Family Recipe')
        ET.SubElement(head, 'date').text = recipe_data.get('date', datetime.now().strftime('%Y-%m-%d'))
        ET.SubElement(head, 'description').text = recipe_data.get('description', '')
        ET.SubElement(head, 'yield').text = recipe_data.get('yield', '')
        ET.SubElement(head, 'preptime').text = recipe_data.get('preptime', '')
        ET.SubElement(head, 'cooktime').text = recipe_data.get('cooktime', '')

        # Categories
        if recipe_data.get('categories'):
            categories = ET.SubElement(head, 'categories')
            for category in recipe_data['categories']:
                ET.SubElement(categories, 'cat').text = category

        # Ingredients
        ingredients = ET.SubElement(recipe_elem, 'ingredients')
        for ingredient in recipe_data.get('ingredients', []):
            ing = ET.SubElement(ingredients, 'ing')

            if ingredient.get('amount') or ingredient.get('unit'):
                amt = ET.SubElement(ing, 'amt')
                if ingredient.get('amount'):
                    ET.SubElement(amt, 'qty').text = ingredient['amount']
                if ingredient.get('unit'):
                    ET.SubElement(amt, 'unit').text = ingredient['unit']

            ET.SubElement(ing, 'item').text = ingredient.get('item', '')

            if ingredient.get('prep'):
                ET.SubElement(ing, 'prep').text = ingredient['prep']

        # Directions
        directions = ET.SubElement(recipe_elem, 'directions')
        for step in recipe_data.get('directions', []):
            if step.strip():
                ET.SubElement(directions, 'step').text = step

        # Notes
        if recipe_data.get('notes'):
            ET.SubElement(recipe_elem, 'note').text = recipe_data['notes']

        # Write XML file
        tree = ET.ElementTree(recipeml)
        ET.indent(tree, space="  ", level=0)
        tree.write(xml_path, encoding='utf-8', xml_declaration=True)

        return True

    except Exception as e:
        print(f"Error saving XML {xml_path}: {e}")
        return False

@app.route('/api/recipes', methods=['GET'])
def get_recipes():
    """Get list of all recipes"""
    try:
        recipes = []
        xml_files = XML_DIR.glob('*.xml')

        for xml_file in xml_files:
            if xml_file.name == 'xml_generation_summary.json':
                continue

            recipe = parse_recipeml(xml_file)
            if recipe:
                recipe['id'] = xml_file.stem
                recipe['filename'] = xml_file.name

                # Check for associated photo
                photo_extensions = ['.jpg', '.jpeg', '.png', '.HEIC']
                photo_found = False

                # Try processed photos first
                for ext in photo_extensions:
                    photo_path = PHOTOS_DIR / f"{xml_file.stem}{ext}"
                    if photo_path.exists():
                        recipe['photo'] = f"/photos/{xml_file.stem}{ext}"
                        photo_found = True
                        break

                # If not found in processed, try original photos
                if not photo_found:
                    for ext in photo_extensions:
                        photo_path = ORIGINALS_DIR / f"{xml_file.stem}{ext}"
                        if photo_path.exists():
                            recipe['photo'] = f"/photos/{xml_file.stem}{ext}"
                            break

                recipes.append(recipe)

        return jsonify(recipes)

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/recipes/<recipe_id>', methods=['GET'])
def get_recipe(recipe_id):
    """Get a single recipe by ID"""
    try:
        xml_path = XML_DIR / f"{recipe_id}.xml"
        if not xml_path.exists():
            return jsonify({'error': 'Recipe not found'}), 404

        recipe = parse_recipeml(xml_path)
        if recipe:
            recipe['id'] = recipe_id
            recipe['filename'] = xml_path.name

            # Check for associated photo - try processed first, then originals
            photo_extensions = ['.jpg', '.jpeg', '.png', '.HEIC']
            photo_found = False

            # Try processed photos first
            for ext in photo_extensions:
                photo_path = PHOTOS_DIR / f"{recipe_id}{ext}"
                if photo_path.exists():
                    recipe['photo'] = f"/photos/{recipe_id}{ext}"
                    photo_found = True
                    break

            # If not found in processed, try original photos
            if not photo_found:
                for ext in photo_extensions:
                    photo_path = ORIGINALS_DIR / f"{recipe_id}{ext}"
                    if photo_path.exists():
                        recipe['photo'] = f"/photos/{recipe_id}{ext}"
                        break

            return jsonify(recipe)
        else:
            return jsonify({'error': 'Failed to parse recipe'}), 500

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/recipes/<recipe_id>', methods=['PUT'])
def update_recipe(recipe_id):
    """Update a recipe"""
    try:
        xml_path = XML_DIR / f"{recipe_id}.xml"
        recipe_data = request.json

        if save_recipeml(recipe_data, xml_path):
            return jsonify({'message': 'Recipe updated successfully'})
        else:
            return jsonify({'error': 'Failed to save recipe'}), 500

    except Exception as e:
        return jsonify({'error': str(e)}), 500

@app.route('/api/recipes/<recipe_id>', methods=['DELETE'])
def delete_recipe(recipe_id):
    """Delete a recipe"""
    try:
        xml_path = XML_DIR / f"{recipe_id}.xml"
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
        # Try processed photos first
        processed_path = PHOTOS_DIR / filename
        if processed_path.exists():
            return send_from_directory(PHOTOS_DIR, filename)

        # Try original photos
        original_path = ORIGINALS_DIR / filename
        if original_path.exists():
            return send_from_directory(ORIGINALS_DIR, filename)

        return jsonify({'error': 'Photo not found'}), 404
    except Exception as e:
        return jsonify({'error': str(e)}), 404

@app.route('/api/ocr/<recipe_id>')
def get_ocr_text(recipe_id):
    """Get original OCR text for a recipe"""
    try:
        ocr_path = OCR_DIR / f"{recipe_id}.txt"
        if ocr_path.exists():
            with open(ocr_path, 'r', encoding='utf-8') as f:
                content = f.read()
            return jsonify({'text': content})
        else:
            return jsonify({'error': 'OCR text not found'}), 404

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

        # Run the book export script using sys.executable (current Python)
        import sys
        result = subprocess.run([
            sys.executable, 'pipeline/export_book.py',
            '--output', 'exports/book',
            '--title', "Granny's Recipe Collection",
            '--author', 'Family Collection'
        ], capture_output=True, text=True, cwd=Path(__file__).parent.parent.parent)

        if result.returncode == 0:
            return jsonify({
                'success': True,
                'message': 'Cookbook PDF generated successfully!',
                'output_dir': 'exports/book',
                'details': result.stdout
            })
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

if __name__ == '__main__':
    # Ensure directories exist
    XML_DIR.mkdir(parents=True, exist_ok=True)
    PHOTOS_DIR.mkdir(parents=True, exist_ok=True)
    ORIGINALS_DIR.mkdir(parents=True, exist_ok=True)
    OCR_DIR.mkdir(parents=True, exist_ok=True)

    app.run(debug=True, port=5001)