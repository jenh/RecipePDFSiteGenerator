#!/usr/bin/env python3
"""
Book Export Generator for Recipe Collections
Creates a PDF book from RecipeML files using LaTeX
"""

import os
import json
import re
import shutil
import subprocess
import sys
from pathlib import Path
from datetime import datetime
from PIL import Image
from dotenv import load_dotenv

PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.recipe_utils import (
    BOOK_CHAPTERS,
    assign_recipe_chapter,
    chapter_sort_index,
    find_imagemagick_binary,
    load_book_introduction,
    parse_recipeml,
)

# Load environment variables
load_dotenv()

def get_config():
    """Get configuration from environment variables with defaults"""
    return {
        'collection_title': os.getenv('COLLECTION_TITLE', 'Recipe Collection'),
        'collection_subtitle': os.getenv('COLLECTION_SUBTITLE', 'A digital archive of cherished recipes'),
        'author_name': os.getenv('AUTHOR_NAME', 'Family Collection'),
        'copyright_holder': os.getenv('COPYRIGHT_HOLDER', 'Family Recipe Collection'),
        'pdf_title': os.getenv('PDF_TITLE', 'Recipe Collection'),
        'pdf_author': os.getenv('PDF_AUTHOR', 'Family Collection'),
        'photos_dir': os.getenv('PHOTOS_DIR', 'photos'),
        'data_dir': os.getenv('DATA_DIR', 'data'),
        'output_dir': os.getenv('OUTPUT_DIR', 'output')
    }

def escape_latex(text):
    """Escape special LaTeX characters and normalize OCR glyphs in a single pass."""
    if not text:
        return ""

    # Normalize common OCR Cyrillic homoglyphs & collapse excessive blank lines
    cleaned = str(text).translate(str.maketrans({
        '\u0430': 'a',  # Cyrillic a
        '\u0435': 'e',  # Cyrillic e
        '\u043e': 'o',  # Cyrillic o
        '\u0440': 'p',  # Cyrillic r (looks like p)
        '\u0441': 'c',  # Cyrillic c
        '\u0445': 'x',  # Cyrillic x
        '\u0420': 'P',  # Cyrillic R
        '\u0410': 'A',  # Cyrillic A
    }))

    latex_chars = {
        '\\': r'\textbackslash{}',
        '&': r'\&',
        '%': r'\%',
        '$': r'\$',
        '#': r'\#',
        '^': r'\textasciicircum{}',
        '_': r'\_',
        '{': r'\{',
        '}': r'\}',
        '~': r'\textasciitilde{}',
        # Unicode fractions
        '⅓': r'1/3',
        '⅔': r'2/3',
        '¼': r'1/4',
        '¾': r'3/4',
        '½': r'1/2',
        '⅛': r'1/8',
        '⅜': r'3/8',
        '⅝': r'5/8',
        '⅞': r'7/8',
        # Other common Unicode characters
        '°': r'$^\circ$',
        '\u2109': r'$^\circ$F',
        '\u2103': r'$^\circ$C',
        '–': r'--',
        '—': r'---',
        '\u2018': r"'",
        '\u2019': r"'",
        '\u201c': r'``',
        '\u201d': r"''",
        '\u2026': r'...',
    }

    pattern = re.compile('|'.join(re.escape(k) for k in latex_chars))
    return pattern.sub(lambda m: latex_chars[m.group(0)], cleaned)

def auto_rotate_image(src_path, dest_path, max_width=1200, quality=78):
    """Auto-rotate, resize, and optimize image for compact PDF embedding."""
    try:
        with Image.open(src_path) as img:
            if hasattr(img, '_getexif') and img._getexif():
                exif = img._getexif()
                orientation = exif.get(274, 1)

                if orientation == 3:
                    img = img.rotate(180, expand=True)
                elif orientation == 6:
                    img = img.rotate(270, expand=True)
                elif orientation == 8:
                    img = img.rotate(90, expand=True)

            rgb_img = img.convert('RGB')
            if rgb_img.width > max_width:
                new_height = int(rgb_img.height * (max_width / rgb_img.width))
                rgb_img = rgb_img.resize((max_width, new_height), Image.Resampling.LANCZOS)

            rgb_img.save(dest_path, 'JPEG', quality=quality, optimize=True)
            return True
    except Exception as e:
        print(f"Warning: Could not auto-rotate {src_path}: {e}")
        shutil.copy2(src_path, dest_path)
        return False

def copy_recipe_photos(recipes, output_dir, photos_dirs=None):
    """Copy and process recipe photos for LaTeX"""
    photos_dir = output_dir / 'photos'
    search_dirs = [Path(d) for d in (photos_dirs or (Path('data/processed'), Path('photos')))]

    # Clear existing photos and recreate directory to ensure fresh copies
    if photos_dir.exists():
        shutil.rmtree(photos_dir)
    photos_dir.mkdir(parents=True, exist_ok=True)

    for recipe in recipes:
        recipe_id = recipe['id']

        # Look for photos in various locations
        photo_extensions = ['.jpg', '.jpeg', '.png']
        photo_found = False

        # Try explicit <photo> / <media><image src=...> reference first
        photo_file = recipe.get('photo_file')
        if photo_file:
            safe_name = Path(photo_file).name
            for candidate_dir in search_dirs:
                candidate = candidate_dir / safe_name
                if candidate.exists():
                    dest_path = photos_dir / f"{recipe_id}.jpg"
                    auto_rotate_image(candidate, dest_path)
                    recipe['photo_path'] = f"photos/{recipe_id}.jpg"
                    photo_found = True
                    break

        # Try stem match across search directories
        if not photo_found:
            for candidate_dir in search_dirs:
                if not candidate_dir.exists():
                    continue
                for ext in photo_extensions + ['.HEIC']:
                    photo_path = candidate_dir / f"{recipe_id}{ext}"
                    if photo_path.exists():
                        dest_path = photos_dir / f"{recipe_id}.jpg"
                        if ext.lower() == '.heic':
                            temp_jpg = photos_dir / f"{recipe_id}_temp.jpg"
                            im_bin = find_imagemagick_binary()
                            if im_bin:
                                try:
                                    subprocess.run([im_bin, str(photo_path), str(temp_jpg)], check=True)
                                    auto_rotate_image(temp_jpg, dest_path)
                                    temp_jpg.unlink()
                                    recipe['photo_path'] = f"photos/{recipe_id}.jpg"
                                    photo_found = True
                                except (subprocess.CalledProcessError, FileNotFoundError):
                                    print(f"Warning: Could not convert {photo_path} to JPG")
                            else:
                                print(f"Warning: ImageMagick not found; could not convert {photo_path}")
                        else:
                            auto_rotate_image(photo_path, dest_path)
                            recipe['photo_path'] = f"photos/{recipe_id}.jpg"
                            photo_found = True
                        break
                if photo_found:
                    break

def load_all_recipes(xml_dir='data/xml'):
    """Load all recipes recursively from RecipeML XML files"""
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

    # Sort recipes by title
    recipes.sort(key=lambda r: (r.get('title') or '').lower())
    return recipes

def create_latex_template(config):
    """Create compact one-recipe-per-page LaTeX template for the cookbook"""
    template = r"""
\documentclass[10pt,letterpaper,oneside]{article}

% Packages
\usepackage[utf8]{inputenc}
\usepackage[T1]{fontenc}
\usepackage{geometry}
\usepackage{graphicx}
\usepackage{fancyhdr}
\usepackage{titlesec}
\usepackage{enumitem}
\usepackage{multicol}
\usepackage{xcolor}
\usepackage{tcolorbox}
\usepackage{tocloft}

% Compact printable margins
\geometry{
    letterpaper,
    left=0.6in,
    right=0.6in,
    top=0.55in,
    bottom=0.55in,
    headheight=20pt,
    headsep=10pt,
    footskip=16pt
}

% Colors
\definecolor{recipecolor}{RGB}{0,51,102}
\definecolor{lightbrown}{RGB}{241,245,250}
\definecolor{softborder}{RGB}{194,207,223}

% Hyperref package (must be loaded after color definitions)
\usepackage[
    colorlinks=true,
    linkcolor=recipecolor,
    urlcolor=recipecolor,
    citecolor=recipecolor,
    bookmarks=true,
    bookmarksnumbered=true,
    pdfpagemode=UseOutlines,
    pdftitle={PDF_TITLE_PLACEHOLDER},
    pdfauthor={PDF_AUTHOR_PLACEHOLDER}
]{hyperref}

% Compact headers and footers
\pagestyle{fancy}
\fancyhf{}
\fancyhead[L]{\small\color{recipecolor}\rightmark}
\fancyhead[R]{\small\thepage}
\renewcommand{\headrulewidth}{0.4pt}
\renewcommand{\headrule}{\hbox to\headwidth{\color{softborder}\leaders\hrule height \headrulewidth\hfill}}

% Clean single-column TOC spacing (no section numbers, bold brown chapters with page numbers)
\setcounter{secnumdepth}{0}
\setlength{\cftbeforesecskip}{1.8pt}
\setlength{\cftsecindent}{1.2em}
\renewcommand{\cftsecfont}{\small}
\renewcommand{\cftsecpagefont}{\small}
\renewcommand{\cftsecleader}{\cftdotfill{\cftdotsep}}
\setcounter{tocdepth}{2}

% Chapter heading styling inside the TOC
\setlength{\cftbeforepartskip}{9pt}
\renewcommand{\cftpartfont}{\normalsize\bfseries\color{recipecolor}}
\renewcommand{\cftpartpagefont}{\normalsize\bfseries\color{recipecolor}}
\renewcommand{\cftpartleader}{\hfill}
\newcommand{\currentchapter}{}
\newcommand{\cookchapter}[2]{%
    \clearpage%
    \thispagestyle{empty}%
    \renewcommand{\currentchapter}{#1}%
    \phantomsection%
    \addcontentsline{toc}{part}{#1}%
    \vspace*{\fill}%
    \begin{center}%
        {\color{softborder}\rule{0.35\textwidth}{0.8pt}}\par%
        \vspace{1.2em}%
        {\Huge\bfseries\color{recipecolor} #1\par}%
        \vspace{0.8em}%
        {\large\itshape\color{darkgray} #2\par}%
        \vspace{1.2em}%
        {\color{softborder}\rule{0.35\textwidth}{0.8pt}}\par%
    \end{center}%
    \vspace*{\fill}%
    \clearpage%
}

% Section formatting (recipe header bar)
\titleformat{\section}
  {\normalfont\Large\bfseries\color{recipecolor}}
  {}{0pt}{}[{\color{recipecolor}\titlerule[0.8pt]}\vspace{0.25em}]
\titlespacing*{\section}{0pt}{0pt}{4pt}

% Tight list spacing
\setlist[itemize]{nosep, leftmargin=1.15em, topsep=2pt, itemsep=1.5pt, partopsep=0pt}
\setlist[enumerate]{nosep, leftmargin=1.5em, topsep=2pt, itemsep=2.5pt, partopsep=0pt}

% Recipe card boxes
\newtcolorbox{recipebox}{
    colback=lightbrown,
    colframe=softborder,
    boxrule=0.8pt,
    arc=4pt,
    left=8pt,
    right=8pt,
    top=7pt,
    bottom=7pt
}

\newtcolorbox{ingredientbox}{
    colback=white,
    colframe=softborder,
    boxrule=0.5pt,
    arc=3pt,
    left=7pt,
    right=7pt,
    top=6pt,
    bottom=6pt
}

% Auto-fit safety net: keeps normal recipes at full 10pt size and gently scales
% down only unusually long recipes so every recipe stays on ONE single page.
\newsavebox{\recipecontentbox}
\newlength{\maxrecipeheight}
\setlength{\maxrecipeheight}{8.5in}
\newlength{\currentrecipeheight}

\newcommand{\fitrecipebody}[1]{%
    \begin{lrbox}{\recipecontentbox}%
        \begin{minipage}[t]{\textwidth}%
            #1%
        \end{minipage}%
    \end{lrbox}%
    \setlength{\currentrecipeheight}{\dimexpr\ht\recipecontentbox+\dp\recipecontentbox\relax}%
    \ifdim\currentrecipeheight>\maxrecipeheight%
        \begin{center}\vspace{-0.4em}%
        \resizebox*{!}{\maxrecipeheight}{\usebox{\recipecontentbox}}%
        \end{center}%
    \else%
        \noindent\usebox{\recipecontentbox}%
    \fi%
}

% Custom commands
\newcommand{\recipetitle}[2]{%
    \section{#1}\label{recipe:#2}%
    \if\relax\detokenize\expandafter{\currentchapter}\relax%
        \markright{#1}%
    \else%
        \markright{\currentchapter\enspace\textbar\enspace #1}%
    \fi%
    \nopagebreak[4]%
}

\newcommand{\recipemeta}[3]{%
    {\small\color{darkgray}%
    \if\relax\detokenize{#1}\relax\else\textbf{Serves:} #1 \quad \fi%
    \if\relax\detokenize{#2}\relax\else\textbf{Prep:} #2 \quad \fi%
    \if\relax\detokenize{#3}\relax\else\textbf{Cook:} #3\fi%
    }%
}

% Document
\begin{document}

% Title page
\begin{titlepage}
    \centering
    \vspace*{1.5cm}

    {\Huge\bfseries\color{recipecolor} {{ cookbook_title }} \par}
    \vspace{0.7cm}
    {\Large\itshape {{ cookbook_subtitle }} \par}
    \vspace{1.2cm}
    {{ cover_image_block }}
    {\color{recipecolor}\rule{0.45\textwidth}{1pt}\par}
    \vspace{0.8cm}
    {\large {{ recipe_count }} Family Recipes \par}

    \vfill

    {\large {{ author_name }} \par}
    \vspace{0.4cm}
    {\large {{ generation_date }} \par}
\end{titlepage}

% Clean single-column Table of Contents with full-width header and rule
\thispagestyle{plain}
{\LARGE\bfseries\color{recipecolor}Contents}\par
\vspace{0.35em}
{\color{recipecolor}\hrule height 1pt}
\vspace{0.8em}
\makeatletter
\@starttoc{toc}
\makeatother
\clearpage

% Introduction
\section*{Introduction}
\addcontentsline{toc}{section}{Introduction}
\pdfbookmark[1]{Introduction}{introduction}

{{ intro_content }}

\clearpage

% Recipes start here (one recipe per page)

{{ recipe_content }}

\end{document}
"""

    # Replace config placeholders
    template = template.replace('{PDF_TITLE_PLACEHOLDER}', config['pdf_title'])
    template = template.replace('{PDF_AUTHOR_PLACEHOLDER}', config['pdf_author'])

    return template

def generate_recipe_latex(recipe):
    """Generate compact single-page LaTeX card for one recipe"""
    latex = []

    title = escape_latex(recipe.get('title', 'Untitled Recipe'))
    recipe_id = recipe.get('id', 'unknown')
    safe_label = recipe_id.replace(' ', '-').replace("'", "").replace('"', '').replace('&', 'and')

    # Keep title/label/markright outside the lrbox so TOC links and headers stay exact
    latex.append(f"\\recipetitle{{{title}}}{{{safe_label}}}")

    body = []

    # Compact header row: metadata/description/categories on left, framed photo on right
    # Recipe metadata (guard against runaway LLM strings blowing up pdflatex bufsize)
    yield_val = escape_latex((recipe.get('yield', '') or '')[:120])
    prep_time = escape_latex((recipe.get('preptime', '') or '')[:80])
    cook_time = escape_latex((recipe.get('cooktime', '') or '')[:80])
    desc_text = escape_latex(re.sub(r'\s+', ' ', recipe.get('description', '')).strip()[:1500])
    categories = [escape_latex(c) for c in recipe.get('categories', []) if c and str(c).strip()]
    has_photo = bool(recipe.get('photo_path'))

    header_left = []
    if yield_val or prep_time or cook_time:
        header_left.append(f"\\recipemeta{{{yield_val}}}{{{prep_time}}}{{{cook_time}}}\\par\\vspace{{0.3em}}")
    if desc_text:
        header_left.append(f"\\noindent\\textit{{{desc_text}}}\\par\\vspace{{0.25em}}")
    if categories:
        cat_line = ' \\textbullet\\ '.join(categories[:6])
        header_left.append(f"\\noindent{{\\footnotesize\\color{{recipecolor}}\\textbf{{Categories:}} {cat_line}}}\\par")

    if has_photo and header_left:
        body.append("\\begin{minipage}[t]{0.47\\textwidth}")
        body.append("\\vspace{0pt}")
        body.extend(header_left)
        body.append("\\end{minipage}\\hfill")
        body.append("\\begin{minipage}[t]{0.50\\textwidth}")
        body.append("\\vspace{0pt}\\raggedleft")
        body.append(f"\\fcolorbox{{softborder}}{{white}}{{\\includegraphics[width=0.96\\linewidth,height=3.3in,keepaspectratio]{{{recipe['photo_path']}}}}}")
        body.append("\\end{minipage}")
        body.append("\\par\\vspace{0.5em}")
    elif has_photo:
        body.append("\\begin{center}")
        body.append(f"\\fcolorbox{{softborder}}{{white}}{{\\includegraphics[width=0.80\\textwidth,height=3.4in,keepaspectratio]{{{recipe['photo_path']}}}}}")
        body.append("\\end{center}")
        body.append("\\vspace{0.3em}")
    elif header_left:
        body.extend(header_left)
        body.append("\\vspace{0.3em}")

    # Main recipe card box: 38% ingredients | 59% instructions
    body.append("\\begin{recipebox}")
    body.append("\\begin{minipage}[t]{0.37\\linewidth}")
    body.append("\\vspace{0pt}")
    body.append("{\\normalsize\\bfseries\\color{recipecolor}Ingredients}\\par\\vspace{0.25em}")
    body.append("\\begin{ingredientbox}")
    body.append("{\\small")
    body.append("\\begin{itemize}")

    ingredients = recipe.get('ingredients', [])
    valid_ingredients = []
    for ingredient in ingredients:
        amount = escape_latex(ingredient.get('amount', ''))
        unit = escape_latex(ingredient.get('unit', ''))
        item = escape_latex(ingredient.get('item', ''))
        prep = escape_latex(ingredient.get('prep', ''))

        ingredient_text = f"{amount} {unit} {item}".strip()
        if prep:
            ingredient_text += f" ({prep})"
        if ingredient_text.strip():
            valid_ingredients.append(ingredient_text)

    if valid_ingredients:
        for ingredient_text in valid_ingredients:
            body.append(f"\\item {ingredient_text}")
    else:
        body.append("\\item No ingredients listed")

    body.append("\\end{itemize}")
    body.append("}")
    body.append("\\end{ingredientbox}")
    body.append("\\end{minipage}\\hfill")

    body.append("\\begin{minipage}[t]{0.59\\linewidth}")
    body.append("\\vspace{0pt}")
    body.append("{\\normalsize\\bfseries\\color{recipecolor}Instructions}\\par\\vspace{0.25em}")
    body.append("{\\small")
    body.append("\\begin{enumerate}")

    directions = recipe.get('directions', [])
    valid_directions = [d for d in directions if d and d.strip()]
    if valid_directions:
        for direction in valid_directions:
            direction_text = escape_latex(direction.strip())
            if direction_text:
                body.append(f"\\item {direction_text}")
    else:
        body.append("\\item Instructions not available")

    body.append("\\end{enumerate}")
    body.append("}")
    body.append("\\end{minipage}")

    # Notes (hard-capped so pdflatex never hits bufsize limits)
    if recipe.get('notes'):
        notes = escape_latex(re.sub(r'\s+', ' ', recipe['notes']).strip()[:2000])
        body.append("\\par\\vspace{0.55em}")
        body.append("{\\color{softborder}\\hrule height 0.5pt}\\vspace{0.35em}")
        body.append(f"{{\\footnotesize\\textbf{{\\color{{recipecolor}}Notes:}} \\textit{{{notes}}}}}")

    # Source and date footer
    body.append("\\par\\vspace{0.4em}")
    body.append("\\begin{flushright}")
    source = escape_latex(recipe.get('source', 'Family Recipe'))
    meta_tail = f"Source: {source}"
    if recipe.get('date'):
        meta_tail += f" \\quad|\\quad Date: {escape_latex(recipe['date'])}"
    body.append(f"{{\\footnotesize\\textit{{{meta_tail}}}}}")
    body.append("\\end{flushright}")
    body.append("\\end{recipebox}")

    latex.append("\\fitrecipebody{%")
    latex.extend(body)
    latex.append("}")
    latex.append("\\clearpage")

    return '\n'.join(latex)

def generate_book(
    output_dir,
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
):
    """Generate the complete cookbook"""
    output_dir = Path(output_dir).resolve()
    output_dir.mkdir(parents=True, exist_ok=True)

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

    # Copy photos
    print("Processing photos...")
    photo_sources = (Path(photos_dir),) if photos_dir else None
    copy_recipe_photos(recipes, output_dir, photos_dirs=photo_sources)

    # Generate LaTeX content (grouped by course/chapter by default, or flat A-Z with --flat)
    print("Generating LaTeX content...")
    if flat:
        recipes.sort(key=lambda r: (r.get('title') or '').lower())
        recipe_content = '\n\n'.join([generate_recipe_latex(recipe) for recipe in recipes])
    else:
        for r in recipes:
            r['chapter'] = r.get('chapter') or assign_recipe_chapter(r)
        recipes.sort(key=lambda r: (chapter_sort_index(r['chapter']), (r.get('title') or '').lower()))
        chapter_counts = {}
        for r in recipes:
            chapter_counts[r['chapter']] = chapter_counts.get(r['chapter'], 0) + 1
        blocks = []
        current_chap = None
        for recipe in recipes:
            chap = recipe['chapter']
            if chap != current_chap:
                current_chap = chap
                cnt = chapter_counts[chap]
                subtitle_txt = f"{cnt} {'recipe' if cnt == 1 else 'recipes'}"
                blocks.append(f"\\cookchapter{{{escape_latex(chap)}}}{{{subtitle_txt}}}")
            blocks.append(generate_recipe_latex(recipe))
        recipe_content = '\n\n'.join(blocks)

    # Create main LaTeX document
    config = get_config()
    if title:
        config['collection_title'] = title
        config['pdf_title'] = title
    if subtitle:
        config['collection_subtitle'] = subtitle
    if author:
        config['author_name'] = author
        config['pdf_author'] = author
        config['copyright_holder'] = author
    template = create_latex_template(config)

    # Prefer original authored introduction if found (XML <introduction> or intro file)
    custom_intro = load_book_introduction(xml_dir=xml_dir, intro_file=intro_file)
    if custom_intro:
        print(f"Using original introduction ({len(custom_intro)} paragraph(s))")
        intro_content = '\n\n\\vspace{0.75em}\n\n'.join(
            f"\\noindent {escape_latex(p)}" for p in custom_intro
        )
    else:
        intro_content = (
            f"This collection contains {len(recipes)} cherished family recipes, digitally preserved "
            "for future generations. Each recipe has been carefully transcribed from handwritten originals "
            "while maintaining the authentic character and personal touches that make these recipes special.\n\n"
            "Each recipe is formatted to fit neatly on a single page---ready to print, sleeve, or cook from "
            "right on the counter.\n\n"
            "\\vspace{1em}\n"
            "\\noindent May these recipes bring the same joy, comfort, and delicious memories to your table "
            "as they have to ours."
        )

    # Copy optional cover photo for title page
    cover_image_block = ''
    if cover_image:
        cover_src = Path(cover_image)
        if cover_src.is_file():
            cover_dest = output_dir / 'photos' / 'cover.jpg'
            auto_rotate_image(cover_src, cover_dest, max_width=1400, quality=84)
            cover_image_block = (
                "\\fcolorbox{softborder}{white}{"
                "\\includegraphics[width=0.72\\textwidth,height=4.0in,keepaspectratio]{photos/cover.jpg}"
                "}\\par\\vspace{1.2cm}\n"
            )
            print(f"Using cover image: {cover_src.name}")
        else:
            print(f"Warning: --cover-image not found: {cover_src}")

    latex_content = template.replace('{{ cover_image_block }}', cover_image_block)
    latex_content = latex_content.replace('{{ intro_content }}', intro_content)
    latex_content = latex_content.replace('{{ cookbook_title }}', config['collection_title'])
    latex_content = latex_content.replace('{{ cookbook_subtitle }}', config['collection_subtitle'])
    latex_content = latex_content.replace('{{ author_name }}', config['author_name'])
    latex_content = latex_content.replace('{{ generation_date }}', datetime.now().strftime('%B %Y'))
    latex_content = latex_content.replace('{{ recipe_count }}', str(len(recipes)))
    latex_content = latex_content.replace('{{ recipe_content }}', recipe_content)

    # Write LaTeX file
    tex_file = output_dir / 'cookbook.tex'
    tex_file.write_text(latex_content, encoding='utf-8')

    # Compile PDF
    print("Compiling PDF...")
    pdflatex_bin = shutil.which('pdflatex')
    if not pdflatex_bin and Path('/Library/TeX/texbin/pdflatex').exists():
        pdflatex_bin = '/Library/TeX/texbin/pdflatex'
    if not pdflatex_bin:
        pdflatex_bin = 'pdflatex'

    try:
        # Run pdflatex twice for proper cross-references
        for run in range(2):
            result = subprocess.run([
                pdflatex_bin,
                '-interaction=nonstopmode',
                '-output-directory', str(output_dir),
                str(tex_file)
            ], capture_output=True, text=True, errors='replace', cwd=str(output_dir))

            if result.returncode != 0:
                print(f"LaTeX compilation exited with code {result.returncode} (run {run + 1}):")
                print(result.stdout[-2000:])
                print(result.stderr[-1000:])
                if run == 0:
                    continue  # Try second run anyway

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
    parser.add_argument('--xml-dir', default='data/xml', help='Input directory containing RecipeML XML files (searched recursively)')
    parser.add_argument('--photos-dir', help='Optional custom photos directory (e.g. ../OtherCollection/Recipes/Images)')
    parser.add_argument('--title', help='Override collection title from .env')
    parser.add_argument('--subtitle', help='Override collection subtitle from .env')
    parser.add_argument('--author', help='Override author name from .env')
    parser.add_argument('--intro-file', help='Optional custom introduction file (.xml with <introduction>, .txt, or .md)')
    parser.add_argument('--cover-image', help='Optional cover photo to display on the title page')
    parser.add_argument('--skip-review', action='store_true', help='Exclude all recipes flagged as needs_review')
    parser.add_argument('--skip-fragments', action='store_true', help='Exclude only Unknown titles, fragments, and recipes missing ingredients or instructions')
    parser.add_argument('--flat', action='store_true', help='List recipes flat A-Z instead of grouping by course/category')

    args = parser.parse_args()

    success = generate_book(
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
    )
    if not success:
        exit(1)

if __name__ == "__main__":
    main()
