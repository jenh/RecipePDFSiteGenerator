#!/usr/bin/env python3
"""
Website Export Generator for Granny's Recipes
Creates a static website from RecipeML files
"""

import os
import json
import shutil
from pathlib import Path
from datetime import datetime
from jinja2 import Environment, FileSystemLoader
import xml.etree.ElementTree as ET

def parse_recipeml(xml_path):
    """Parse RecipeML XML file to JSON"""
    try:
        tree = ET.parse(xml_path)
        root = tree.getroot()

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

def generate_recipe_slug(title):
    """Generate URL-friendly slug from recipe title"""
    import re
    slug = re.sub(r'[^\w\s-]', '', title.lower())
    slug = re.sub(r'[-\s]+', '-', slug)
    return slug.strip('-')

def copy_static_assets(output_dir):
    """Copy CSS, JS, and other static assets"""
    static_dir = output_dir / 'static'
    static_dir.mkdir(exist_ok=True)

    # Copy photos
    photos_dir = output_dir / 'photos'
    photos_dir.mkdir(exist_ok=True)

    # Copy from processed photos
    processed_dir = Path('data/processed')
    if processed_dir.exists():
        for photo in processed_dir.glob('*'):
            if photo.suffix.lower() in ['.jpg', '.jpeg', '.png']:
                shutil.copy2(photo, photos_dir)

    # Copy from original photos
    originals_dir = Path('photos')
    if originals_dir.exists():
        for photo in originals_dir.glob('*'):
            if photo.suffix.lower() in ['.jpg', '.jpeg', '.png', '.heic']:
                # Convert HEIC to JPG for web
                if photo.suffix.lower() == '.heic':
                    jpg_name = photo.stem + '.jpg'
                    jpg_path = photos_dir / jpg_name
                    if not jpg_path.exists():
                        # Use ImageMagick to convert if available
                        import subprocess
                        try:
                            subprocess.run(['convert', str(photo), str(jpg_path)], check=True)
                        except (subprocess.CalledProcessError, FileNotFoundError):
                            print(f"Warning: Could not convert {photo} to JPG")
                else:
                    if not (photos_dir / photo.name).exists():
                        shutil.copy2(photo, photos_dir)

def load_all_recipes():
    """Load all recipes from XML files"""
    xml_dir = Path('data/xml')
    recipes = []

    if not xml_dir.exists():
        print("No XML directory found. Run the OCR and AI processing first.")
        return recipes

    for xml_file in xml_dir.glob('*.xml'):
        if xml_file.name.endswith('_summary.json'):
            continue

        recipe = parse_recipeml(xml_file)
        if recipe:
            recipe['id'] = xml_file.stem
            recipe['slug'] = generate_recipe_slug(recipe.get('title', xml_file.stem))

            # Check for photo
            photo_extensions = ['.jpg', '.jpeg', '.png']
            for ext in photo_extensions:
                photo_name = f"{xml_file.stem}{ext}"
                if (Path('data/processed') / photo_name).exists() or (Path('photos') / photo_name).exists():
                    recipe['photo'] = f"photos/{photo_name}"
                    break
                # Also check for HEIC converted to JPG
                if (Path('photos') / f"{xml_file.stem}.HEIC").exists():
                    recipe['photo'] = f"photos/{xml_file.stem}.jpg"
                    break

            recipes.append(recipe)

    return recipes

def create_templates():
    """Create Jinja2 templates for the website"""
    templates_dir = Path('templates/website')
    templates_dir.mkdir(parents=True, exist_ok=True)

    # Base template
    base_template = """<!DOCTYPE html>
<html lang="en">
<head>
    <meta charset="UTF-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{% block title %}Granny's Recipe Collection{% endblock %}</title>
    <link rel="stylesheet" href="static/styles.css">
</head>
<body>
    <header>
        <div class="container">
            <h1><a href="index.html">Granny's Recipe Collection</a></h1>
            <p>A digital archive of cherished family recipes</p>
        </div>
    </header>

    <main class="container">
        {% block content %}{% endblock %}
    </main>

    <footer>
        <div class="container">
            <p>&copy; {{ current_year }} Family Recipe Collection</p>
            <p>Generated on {{ generation_date }}</p>
        </div>
    </footer>
</body>
</html>"""

    # Index template
    index_template = """{% extends "base.html" %}

{% block content %}
<div class="recipe-grid">
    {% for recipe in recipes %}
    <div class="recipe-card">
        <a href="recipe-{{ recipe.slug }}.html">
            <div class="recipe-image">
                {% if recipe.photo %}
                <img src="{{ recipe.photo }}" alt="{{ recipe.title }}">
                {% else %}
                <div class="no-image">No Image</div>
                {% endif %}
            </div>
            <div class="recipe-content">
                <h3>{{ recipe.title or "Untitled Recipe" }}</h3>
                {% if recipe.yield or recipe.preptime or recipe.cooktime %}
                <div class="recipe-meta">
                    {% if recipe.yield %}Serves: {{ recipe.yield }}{% endif %}
                    {% if recipe.preptime %} | Prep: {{ recipe.preptime }}{% endif %}
                    {% if recipe.cooktime %} | Cook: {{ recipe.cooktime }}{% endif %}
                </div>
                {% endif %}
                {% if recipe.description %}
                <p>{{ recipe.description }}</p>
                {% endif %}
            </div>
        </a>
    </div>
    {% endfor %}
</div>

{% if not recipes %}
<div class="no-recipes">
    <p>No recipes found. Please process some photos first!</p>
</div>
{% endif %}
{% endblock %}"""

    # Recipe detail template
    recipe_template = """{% extends "base.html" %}

{% block title %}{{ recipe.title }} - Granny's Recipe Collection{% endblock %}

{% block content %}
<div class="recipe-detail">
    <div class="recipe-header">
        <h1>{{ recipe.title or "Untitled Recipe" }}</h1>
        {% if recipe.yield or recipe.preptime or recipe.cooktime %}
        <div class="recipe-meta">
            {% if recipe.yield %}<span>Serves: {{ recipe.yield }}</span>{% endif %}
            {% if recipe.preptime %}<span>Prep: {{ recipe.preptime }}</span>{% endif %}
            {% if recipe.cooktime %}<span>Cook: {{ recipe.cooktime }}</span>{% endif %}
        </div>
        {% endif %}
        {% if recipe.description %}
        <p class="description">{{ recipe.description }}</p>
        {% endif %}
    </div>

    <div class="recipe-content">
        {% if recipe.photo %}
        <div class="recipe-photo">
            <img src="{{ recipe.photo }}" alt="{{ recipe.title }}">
        </div>
        {% endif %}

        <div class="recipe-details">
            <div class="ingredients">
                <h2>Ingredients</h2>
                <ul>
                {% for ingredient in recipe.ingredients %}
                    <li>
                        {% if ingredient.amount %}{{ ingredient.amount }}{% endif %}
                        {% if ingredient.unit %} {{ ingredient.unit }}{% endif %}
                        {{ ingredient.item }}
                        {% if ingredient.prep %} ({{ ingredient.prep }}){% endif %}
                    </li>
                {% endfor %}
                </ul>
            </div>

            <div class="directions">
                <h2>Instructions</h2>
                <ol>
                {% for step in recipe.directions %}
                    <li>{{ step }}</li>
                {% endfor %}
                </ol>
            </div>
        </div>
    </div>

    {% if recipe.notes %}
    <div class="recipe-notes">
        <h2>Notes</h2>
        <p>{{ recipe.notes }}</p>
    </div>
    {% endif %}

    <div class="recipe-source">
        <p><strong>Source:</strong> {{ recipe.source or "Family Recipe" }}</p>
        {% if recipe.date %}<p><strong>Date:</strong> {{ recipe.date }}</p>{% endif %}
    </div>

    <div class="navigation">
        <a href="index.html" class="btn">← Back to All Recipes</a>
    </div>
</div>
{% endblock %}"""

    # Write templates
    (templates_dir / 'base.html').write_text(base_template)
    (templates_dir / 'index.html').write_text(index_template)
    (templates_dir / 'recipe.html').write_text(recipe_template)

def create_css():
    """Create CSS styles for the website"""
    css_content = """
/* Granny's Recipe Collection Styles */
* {
    margin: 0;
    padding: 0;
    box-sizing: border-box;
}

body {
    font-family: Georgia, serif;
    line-height: 1.6;
    color: #333;
    background: #f9f7f4;
}

.container {
    max-width: 1200px;
    margin: 0 auto;
    padding: 0 20px;
}

header {
    background: #8b4513;
    color: white;
    padding: 2rem 0;
    text-align: center;
}

header h1 {
    margin-bottom: 0.5rem;
}

header h1 a {
    color: white;
    text-decoration: none;
}

header h1 a:hover {
    text-decoration: underline;
}

main {
    padding: 2rem 0;
    min-height: 60vh;
}

/* Recipe Grid */
.recipe-grid {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(300px, 1fr));
    gap: 20px;
    margin-bottom: 2rem;
}

.recipe-card {
    background: white;
    border-radius: 8px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.1);
    overflow: hidden;
    transition: transform 0.2s;
}

.recipe-card:hover {
    transform: translateY(-2px);
}

.recipe-card a {
    text-decoration: none;
    color: inherit;
    display: block;
}

.recipe-image {
    width: 100%;
    height: 200px;
    background: #eee;
    display: flex;
    align-items: center;
    justify-content: center;
    overflow: hidden;
}

.recipe-image img {
    width: 100%;
    height: 100%;
    object-fit: cover;
}

.no-image {
    color: #999;
    font-style: italic;
}

.recipe-content {
    padding: 1rem;
}

.recipe-content h3 {
    color: #8b4513;
    margin-bottom: 0.5rem;
}

.recipe-meta {
    font-size: 0.9rem;
    color: #666;
    margin-bottom: 0.5rem;
}

.recipe-meta span {
    margin-right: 10px;
}

/* Recipe Detail */
.recipe-detail {
    max-width: 800px;
    margin: 0 auto;
    background: white;
    padding: 2rem;
    border-radius: 8px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.1);
}

.recipe-header {
    text-align: center;
    margin-bottom: 2rem;
    padding-bottom: 1rem;
    border-bottom: 2px solid #8b4513;
}

.recipe-header h1 {
    color: #8b4513;
    margin-bottom: 1rem;
}

.recipe-photo {
    text-align: center;
    margin-bottom: 2rem;
}

.recipe-photo img {
    max-width: 100%;
    max-height: 400px;
    border-radius: 8px;
    box-shadow: 0 2px 8px rgba(0,0,0,0.1);
}

.recipe-details {
    display: grid;
    grid-template-columns: 1fr 1fr;
    gap: 2rem;
    margin-bottom: 2rem;
}

.ingredients, .directions {
    background: #f9f7f4;
    padding: 1.5rem;
    border-radius: 8px;
}

.ingredients h2, .directions h2 {
    color: #8b4513;
    margin-bottom: 1rem;
}

.ingredients ul {
    list-style: none;
    padding-left: 0;
}

.ingredients li {
    margin-bottom: 0.5rem;
    padding: 0.5rem;
    background: white;
    border-radius: 4px;
}

.directions ol {
    padding-left: 1.5rem;
}

.directions li {
    margin-bottom: 1rem;
    padding: 0.5rem;
    background: white;
    border-radius: 4px;
}

.recipe-notes {
    background: #f0f8ff;
    padding: 1.5rem;
    border-radius: 8px;
    margin-bottom: 2rem;
    border-left: 4px solid #8b4513;
}

.recipe-notes h2 {
    color: #8b4513;
    margin-bottom: 1rem;
}

.recipe-source {
    background: #f5f5f5;
    padding: 1rem;
    border-radius: 8px;
    margin-bottom: 2rem;
    font-size: 0.9rem;
}

.navigation {
    text-align: center;
}

.btn {
    display: inline-block;
    background: #8b4513;
    color: white;
    text-decoration: none;
    padding: 0.75rem 1.5rem;
    border-radius: 4px;
    transition: background 0.2s;
}

.btn:hover {
    background: #a0522d;
}

/* No recipes message */
.no-recipes {
    text-align: center;
    padding: 3rem;
    color: #666;
}

/* Footer */
footer {
    background: #333;
    color: white;
    text-align: center;
    padding: 2rem 0;
    margin-top: 3rem;
}

footer p {
    margin-bottom: 0.5rem;
}

/* Responsive Design */
@media (max-width: 768px) {
    .recipe-grid {
        grid-template-columns: 1fr;
    }

    .recipe-details {
        grid-template-columns: 1fr;
    }

    .recipe-detail {
        padding: 1rem;
    }

    .container {
        padding: 0 10px;
    }
}

/* Print Styles */
@media print {
    header, footer, .navigation {
        display: none;
    }

    .recipe-detail {
        box-shadow: none;
        padding: 0;
    }

    .recipe-photo img {
        max-height: 300px;
    }
}
"""
    return css_content

def generate_website(output_dir):
    """Generate the complete static website"""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    print("Loading recipes...")
    recipes = load_all_recipes()

    if not recipes:
        print("No recipes found!")
        return False

    print(f"Found {len(recipes)} recipes")

    # Create templates
    print("Creating templates...")
    create_templates()

    # Set up Jinja2 environment
    env = Environment(loader=FileSystemLoader('templates/website'))

    # Create static assets
    print("Creating static assets...")
    static_dir = output_dir / 'static'
    static_dir.mkdir(exist_ok=True)

    css_content = create_css()
    (static_dir / 'styles.css').write_text(css_content)

    # Copy photos
    print("Copying photos...")
    copy_static_assets(output_dir)

    # Generate index page
    print("Generating index page...")
    index_template = env.get_template('index.html')
    index_html = index_template.render(
        recipes=recipes,
        current_year=datetime.now().year,
        generation_date=datetime.now().strftime('%B %d, %Y')
    )
    (output_dir / 'index.html').write_text(index_html)

    # Generate individual recipe pages
    print("Generating recipe pages...")
    recipe_template = env.get_template('recipe.html')

    for recipe in recipes:
        recipe_html = recipe_template.render(
            recipe=recipe,
            current_year=datetime.now().year,
            generation_date=datetime.now().strftime('%B %d, %Y')
        )
        filename = f"recipe-{recipe['slug']}.html"
        (output_dir / filename).write_text(recipe_html)

    # Generate manifest
    manifest = {
        'generated': datetime.now().isoformat(),
        'recipes_count': len(recipes),
        'recipes': [{'title': r['title'], 'slug': r['slug']} for r in recipes]
    }
    (output_dir / 'manifest.json').write_text(json.dumps(manifest, indent=2))

    print(f"\n✓ Website generated successfully!")
    print(f"✓ Output directory: {output_dir}")
    print(f"✓ Generated {len(recipes)} recipe pages")
    print(f"✓ Open {output_dir}/index.html in your browser")

    return True

def main():
    import argparse

    parser = argparse.ArgumentParser(description='Generate static website from recipes')
    parser.add_argument('--output', default='exports/website', help='Output directory for website')

    args = parser.parse_args()

    success = generate_website(args.output)
    if not success:
        exit(1)

if __name__ == "__main__":
    main()