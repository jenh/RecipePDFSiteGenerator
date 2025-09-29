#!/usr/bin/env python3
"""
Book Export Generator for Granny's Recipes
Creates a PDF book from RecipeML files using LaTeX
"""

import os
import json
import shutil
import subprocess
from pathlib import Path
from datetime import datetime
import xml.etree.ElementTree as ET

def parse_recipeml(xml_path):
    """Parse RecipeML XML file to JSON (same as website export)"""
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

def escape_latex(text):
    """Escape special LaTeX characters"""
    if not text:
        return ""

    # Dictionary of characters to escape
    latex_chars = {
        '&': r'\&',
        '%': r'\%',
        '$': r'\$',
        '#': r'\#',
        '^': r'\textasciicircum{}',
        '_': r'\_',
        '{': r'\{',
        '}': r'\}',
        '~': r'\textasciitilde{}',
        '\\': r'\textbackslash{}',
    }

    escaped = str(text)
    for char, escape in latex_chars.items():
        escaped = escaped.replace(char, escape)

    return escaped

def copy_recipe_photos(recipes, output_dir):
    """Copy and process recipe photos for LaTeX"""
    photos_dir = output_dir / 'photos'
    photos_dir.mkdir(exist_ok=True)

    for recipe in recipes:
        recipe_id = recipe['id']

        # Look for photos in various locations
        photo_extensions = ['.jpg', '.jpeg', '.png']
        photo_found = False

        # Try processed photos first
        processed_dir = Path('data/processed')
        if processed_dir.exists():
            for ext in photo_extensions:
                photo_path = processed_dir / f"{recipe_id}{ext}"
                if photo_path.exists():
                    dest_path = photos_dir / f"{recipe_id}{ext}"
                    shutil.copy2(photo_path, dest_path)
                    recipe['photo_path'] = f"photos/{recipe_id}{ext}"
                    photo_found = True
                    break

        # Try original photos
        if not photo_found:
            originals_dir = Path('photos')
            if originals_dir.exists():
                for ext in photo_extensions + ['.HEIC']:
                    photo_path = originals_dir / f"{recipe_id}{ext}"
                    if photo_path.exists():
                        if ext.lower() == '.heic':
                            # Convert HEIC to JPG for LaTeX
                            dest_path = photos_dir / f"{recipe_id}.jpg"
                            try:
                                subprocess.run(['convert', str(photo_path), str(dest_path)], check=True)
                                recipe['photo_path'] = f"photos/{recipe_id}.jpg"
                                photo_found = True
                            except (subprocess.CalledProcessError, FileNotFoundError):
                                print(f"Warning: Could not convert {photo_path} to JPG")
                        else:
                            dest_path = photos_dir / f"{recipe_id}{ext}"
                            shutil.copy2(photo_path, dest_path)
                            recipe['photo_path'] = f"photos/{recipe_id}{ext}"
                            photo_found = True
                        break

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
            recipes.append(recipe)

    # Sort recipes by title
    recipes.sort(key=lambda r: r.get('title', '').lower())
    return recipes

def create_latex_template():
    """Create LaTeX template for the cookbook"""
    return r"""
\documentclass[11pt,letterpaper]{book}

% Packages
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{geometry}
\usepackage{graphicx}
\usepackage{fancyhdr}
\usepackage{titlesec}
\usepackage{enumitem}
\usepackage{multicol}
\usepackage{wrapfig}
\usepackage{booktabs}
\usepackage{xcolor}
\usepackage{tcolorbox}
\usepackage{etoolbox}

% Page geometry
\geometry{
    letterpaper,
    left=1in,
    right=1in,
    top=1in,
    bottom=1in,
    headheight=14pt
}

% Colors
\definecolor{recipecolor}{RGB}{139,69,19}
\definecolor{lightbrown}{RGB}{245,240,230}

% Headers and footers
\pagestyle{fancy}
\fancyhf{}
\fancyhead[LE,RO]{\thepage}
\fancyhead[LO]{\rightmark}
\fancyhead[RE]{\leftmark}
\renewcommand{\headrulewidth}{0.4pt}

% Chapter and section formatting
\titleformat{\chapter}[display]
  {\normalfont\huge\bfseries\color{recipecolor}}
  {\chaptertitlename\ \thechapter}{20pt}{\Huge}

\titleformat{\section}
  {\normalfont\Large\bfseries\color{recipecolor}}
  {}{0pt}{}

% Custom environments
\newtcolorbox{recipebox}{
    colback=lightbrown,
    colframe=recipecolor,
    boxrule=1pt,
    arc=4pt,
    left=10pt,
    right=10pt,
    top=10pt,
    bottom=10pt
}

\newtcolorbox{ingredientbox}{
    colback=white,
    colframe=recipecolor,
    boxrule=0.5pt,
    arc=2pt,
    left=8pt,
    right=8pt,
    top=8pt,
    bottom=8pt
}

% Custom commands
\newcommand{\recipetitle}[1]{
    \section{#1}
    \markright{#1}
}

\newcommand{\recipemeta}[3]{
    \noindent
    \if\relax\detokenize{#1}\relax\else\textbf{Serves:} #1 \quad \fi
    \if\relax\detokenize{#2}\relax\else\textbf{Prep:} #2 \quad \fi
    \if\relax\detokenize{#3}\relax\else\textbf{Cook:} #3\fi
    \if\relax\detokenize{#1#2#3}\relax\else\vspace{0.5em}\fi
}

\newcommand{\recipephoto}[2]{
    \begin{center}
        \includegraphics[width=0.7\textwidth,height=0.4\textheight,keepaspectratio]{#1}
        \par\textit{#2}
    \end{center}
    \vspace{1em}
}

% Document
\begin{document}

% Title page
\begin{titlepage}
    \centering
    \vspace*{2cm}

    {\Huge\bfseries\color{recipecolor} {{ cookbook_title }} \par}
    \vspace{1cm}
    {\Large {{ cookbook_subtitle }} \par}
    \vspace{2cm}

    \vfill

    {\large {{ author_name }} \par}
    \vspace{0.5cm}
    {\large {{ generation_date }} \par}
\end{titlepage}

% Table of contents
\tableofcontents
\cleardoublepage

% Introduction
\chapter*{Introduction}
\addcontentsline{toc}{chapter}{Introduction}

This collection contains {{ recipe_count }} cherished family recipes, digitally preserved for future generations. Each recipe has been carefully transcribed from handwritten originals using modern technology while maintaining the authentic character and personal touches that make these recipes special.

These recipes represent more than just cooking instructions—they are a connection to our family's culinary heritage, passed down through generations and now preserved in this format to continue that tradition.

\vspace{1em}
\noindent May these recipes bring the same joy, comfort, and delicious memories to your table as they have to ours.

\cleardoublepage

% Recipes
\chapter{Recipes}

{{ recipe_content }}

% Index (if needed)
% \printindex

\end{document}
"""

def generate_recipe_latex(recipe):
    """Generate LaTeX code for a single recipe"""
    latex = []

    # Recipe title
    title = escape_latex(recipe.get('title', 'Untitled Recipe'))
    latex.append(f"\\recipetitle{{{title}}}")

    # Recipe metadata
    yield_val = escape_latex(recipe.get('yield', ''))
    prep_time = escape_latex(recipe.get('preptime', ''))
    cook_time = escape_latex(recipe.get('cooktime', ''))
    latex.append(f"\\recipemeta{{{yield_val}}}{{{prep_time}}}{{{cook_time}}}")

    # Description
    if recipe.get('description'):
        desc = escape_latex(recipe['description'])
        latex.append(f"\\noindent\\textit{{{desc}}}\\par")
        latex.append("\\vspace{0.5em}")

    latex.append("\\begin{recipebox}")

    # Photo
    if recipe.get('photo_path'):
        photo_path = recipe['photo_path']
        latex.append(f"\\recipephoto{{{photo_path}}}{{{title}}}")

    # Ingredients and directions in two columns
    latex.append("\\begin{multicols}{2}")

    # Ingredients
    latex.append("\\subsection*{Ingredients}")
    latex.append("\\begin{ingredientbox}")
    latex.append("\\begin{itemize}[leftmargin=*]")

    for ingredient in recipe.get('ingredients', []):
        amount = escape_latex(ingredient.get('amount', ''))
        unit = escape_latex(ingredient.get('unit', ''))
        item = escape_latex(ingredient.get('item', ''))
        prep = escape_latex(ingredient.get('prep', ''))

        ingredient_text = f"{amount} {unit} {item}".strip()
        if prep:
            ingredient_text += f" ({prep})"

        if ingredient_text.strip():
            latex.append(f"\\item {ingredient_text}")

    latex.append("\\end{itemize}")
    latex.append("\\end{ingredientbox}")

    latex.append("\\columnbreak")

    # Directions
    latex.append("\\subsection*{Instructions}")
    latex.append("\\begin{enumerate}[leftmargin=*]")

    for i, direction in enumerate(recipe.get('directions', []), 1):
        if direction.strip():
            direction_text = escape_latex(direction)
            latex.append(f"\\item {direction_text}")

    latex.append("\\end{enumerate}")
    latex.append("\\end{multicols}")

    # Notes
    if recipe.get('notes'):
        notes = escape_latex(recipe['notes'])
        latex.append("\\vspace{1em}")
        latex.append("\\subsection*{Notes}")
        latex.append(f"\\textit{{{notes}}}")

    # Source and date
    latex.append("\\vspace{1em}")
    latex.append("\\begin{flushright}")
    latex.append("\\small")
    source = escape_latex(recipe.get('source', 'Family Recipe'))
    latex.append(f"\\textit{{Source: {source}}}")
    if recipe.get('date'):
        date = escape_latex(recipe['date'])
        latex.append(f" \\\\ \\textit{{Date: {date}}}")
    latex.append("\\end{flushright}")

    latex.append("\\end{recipebox}")
    latex.append("\\newpage")

    return '\n'.join(latex)

def generate_book(output_dir, cookbook_title="Granny's Recipe Collection", author_name="Family Collection"):
    """Generate the complete cookbook"""
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    print("Loading recipes...")
    recipes = load_all_recipes()

    if not recipes:
        print("No recipes found!")
        return False

    print(f"Found {len(recipes)} recipes")

    # Copy photos
    print("Processing photos...")
    copy_recipe_photos(recipes, output_dir)

    # Generate LaTeX content
    print("Generating LaTeX content...")
    recipe_content = '\n\n'.join([generate_recipe_latex(recipe) for recipe in recipes])

    # Create main LaTeX document
    template = create_latex_template()
    latex_content = template.replace('{{ cookbook_title }}', cookbook_title)
    latex_content = latex_content.replace('{{ cookbook_subtitle }}', 'A Family Recipe Collection')
    latex_content = latex_content.replace('{{ author_name }}', author_name)
    latex_content = latex_content.replace('{{ generation_date }}', datetime.now().strftime('%B %Y'))
    latex_content = latex_content.replace('{{ recipe_count }}', str(len(recipes)))
    latex_content = latex_content.replace('{{ recipe_content }}', recipe_content)

    # Write LaTeX file
    tex_file = output_dir / 'cookbook.tex'
    tex_file.write_text(latex_content, encoding='utf-8')

    # Compile PDF
    print("Compiling PDF...")
    try:
        # Run pdflatex twice for proper cross-references
        for run in range(2):
            result = subprocess.run([
                'pdflatex',
                '-interaction=nonstopmode',
                '-output-directory', str(output_dir),
                str(tex_file)
            ], capture_output=True, text=True, cwd=output_dir)

            if result.returncode != 0:
                print(f"LaTeX compilation failed (run {run + 1}):")
                print(result.stdout)
                print(result.stderr)
                if run == 0:
                    continue  # Try second run anyway
                else:
                    print("LaTeX compilation failed, but .tex file has been generated.")
                    print("You can try compiling manually or install missing LaTeX packages.")
                    print(f"LaTeX source file: {tex_file}")
                    return True  # Still success since .tex was generated

        pdf_file = output_dir / 'cookbook.pdf'
        if pdf_file.exists():
            print(f"\n✓ Cookbook generated successfully!")
            print(f"✓ PDF file: {pdf_file}")
            print(f"✓ LaTeX source: {tex_file}")
            print(f"✓ Generated {len(recipes)} recipe pages")
        else:
            print(f"\n✓ LaTeX source generated successfully!")
            print(f"✓ LaTeX source: {tex_file}")
            print(f"✓ Generated {len(recipes)} recipe pages")
            print("Note: PDF compilation failed, but you can compile manually")

        return True

    except FileNotFoundError:
        print("Warning: pdflatex not found. LaTeX source file has been generated.")
        print("LaTeX source file:", tex_file)
        print("To generate PDF manually:")
        print(f"  cd {output_dir}")
        print("  pdflatex cookbook.tex")
        print("  pdflatex cookbook.tex  # Run twice for cross-references")
        return True  # Still consider this a success since .tex was generated

def main():
    import argparse

    parser = argparse.ArgumentParser(description='Generate PDF cookbook from recipes')
    parser.add_argument('--output', default='exports/book', help='Output directory for book')
    parser.add_argument('--title', default="Granny's Recipe Collection", help='Cookbook title')
    parser.add_argument('--author', default="Family Collection", help='Author name')

    args = parser.parse_args()

    success = generate_book(args.output, args.title, args.author)
    if not success:
        exit(1)

if __name__ == "__main__":
    main()