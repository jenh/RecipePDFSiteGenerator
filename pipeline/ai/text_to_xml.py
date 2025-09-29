#!/usr/bin/env python3
"""
AI Processing Pipeline to convert OCR text to structured RecipeML XML
Uses Gemini 2.5 Flash to parse recipe text and extract structured data
"""

import os
import sys
import json
import re
from pathlib import Path
from datetime import datetime
from jinja2 import Template
import google.generativeai as genai

def setup_gemini():
    """Initialize Gemini AI model"""
    api_key = os.getenv('GOOGLE_API_KEY')
    if not api_key:
        print("Error: GOOGLE_API_KEY environment variable not set")
        sys.exit(1)

    genai.configure(api_key=api_key)
    return genai.GenerativeModel('gemini-2.5-flash')

def create_recipe_extraction_prompt():
    """Create the prompt for extracting structured recipe data"""
    return """
You are a recipe parsing expert. Extract structured recipe information from the provided handwritten recipe text.

Please analyze the text and return a JSON object with the following structure:

{
  "title": "Recipe name",
  "description": "Brief description if any",
  "yield": "Number of servings/portions",
  "preptime": "Preparation time if mentioned",
  "cooktime": "Cooking time if mentioned",
  "categories": ["category1", "category2"],
  "ingredients": [
    {
      "amount": "quantity number",
      "unit": "measurement unit",
      "item": "ingredient name",
      "prep": "preparation notes (diced, chopped, etc.)"
    }
  ],
  "directions": [
    "Step 1 instruction",
    "Step 2 instruction"
  ],
  "notes": "Any additional notes or variations"
}

Guidelines:
1. Extract ingredients with amounts, units, and preparation methods
2. Break directions into logical steps
3. Preserve original language and terminology
4. If amounts are unclear, include them as written
5. Guess reasonable categories based on recipe type
6. Include any variations or notes mentioned
7. If information is missing, use empty string or empty array
8. Return ONLY the JSON object, no other text

Recipe text to parse:
"""

def parse_recipe_text(text, model):
    """Use Gemini to parse recipe text into structured data"""
    try:
        prompt = create_recipe_extraction_prompt()
        full_prompt = prompt + "\n" + text

        response = model.generate_content(full_prompt)

        if not response.text:
            print("No response from Gemini")
            return None

        # Extract JSON from response
        response_text = response.text.strip()

        # Handle cases where model returns markdown code blocks
        if response_text.startswith('```json'):
            response_text = response_text[7:-3].strip()
        elif response_text.startswith('```'):
            response_text = response_text[3:-3].strip()

        try:
            recipe_data = json.loads(response_text)
            return recipe_data
        except json.JSONDecodeError as e:
            print(f"JSON parsing error: {e}")
            print(f"Response text: {response_text[:500]}...")
            return None

    except Exception as e:
        print(f"Error parsing recipe text: {e}")
        return None

def validate_recipe_data(data):
    """Validate and clean recipe data"""
    required_fields = ['title', 'ingredients', 'directions']

    for field in required_fields:
        if field not in data or not data[field]:
            print(f"Warning: Missing required field '{field}'")
            if field == 'ingredients':
                data[field] = []
            elif field == 'directions':
                data[field] = []
            else:
                data[field] = "Unknown"

    # Ensure ingredients is a list of dicts
    if not isinstance(data['ingredients'], list):
        data['ingredients'] = []

    for i, ingredient in enumerate(data['ingredients']):
        if not isinstance(ingredient, dict):
            data['ingredients'][i] = {'item': str(ingredient), 'amount': '', 'unit': '', 'prep': ''}

    # Ensure directions is a list
    if not isinstance(data['directions'], list):
        if isinstance(data['directions'], str):
            data['directions'] = [data['directions']]
        else:
            data['directions'] = []

    return data

def generate_xml(recipe_data, template_path):
    """Generate RecipeML XML from structured data"""
    try:
        with open(template_path, 'r') as f:
            template_content = f.read()

        template = Template(template_content)

        # Add current date if not provided
        if 'date' not in recipe_data or not recipe_data['date']:
            recipe_data['date'] = datetime.now().strftime('%Y-%m-%d')

        xml_content = template.render(**recipe_data)
        return xml_content

    except Exception as e:
        print(f"Error generating XML: {e}")
        return None

def process_ocr_file(ocr_file_path, output_dir, model, template_path):
    """Process a single OCR text file to XML"""
    try:
        ocr_file_path = Path(ocr_file_path)

        # Read OCR text
        with open(ocr_file_path, 'r', encoding='utf-8') as f:
            content = f.read()

        # Extract just the recipe text (skip header comments)
        lines = content.split('\n')
        text_lines = [line for line in lines if not line.startswith('#')]
        recipe_text = '\n'.join(text_lines).strip()

        if not recipe_text:
            print(f"No recipe text found in {ocr_file_path}")
            return None

        print(f"Processing: {ocr_file_path.name}")

        # Parse with AI
        recipe_data = parse_recipe_text(recipe_text, model)
        if not recipe_data:
            print(f"Failed to parse recipe from {ocr_file_path}")
            return None

        # Validate data
        recipe_data = validate_recipe_data(recipe_data)

        # Generate XML
        xml_content = generate_xml(recipe_data, template_path)
        if not xml_content:
            print(f"Failed to generate XML for {ocr_file_path}")
            return None

        # Save XML file
        xml_filename = ocr_file_path.stem + '.xml'
        xml_output_path = Path(output_dir) / xml_filename

        with open(xml_output_path, 'w', encoding='utf-8') as f:
            f.write(xml_content)

        print(f"✓ Generated XML: {xml_output_path}")

        return {
            'ocr_file': str(ocr_file_path),
            'xml_file': str(xml_output_path),
            'recipe_data': recipe_data
        }

    except Exception as e:
        print(f"Error processing {ocr_file_path}: {e}")
        return None

def process_all_ocr_files(ocr_dir, output_dir, template_path):
    """Process all OCR text files to XML"""
    ocr_dir = Path(ocr_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(exist_ok=True)

    # Find all OCR text files
    ocr_files = list(ocr_dir.glob('*.txt'))
    # Exclude summary file
    ocr_files = [f for f in ocr_files if f.name != 'processing_summary.txt']

    if not ocr_files:
        print(f"No OCR text files found in {ocr_dir}")
        return []

    print(f"Found {len(ocr_files)} OCR files to process")

    # Initialize Gemini
    print("Initializing Gemini 2.5 Flash model...")
    model = setup_gemini()

    results = []
    for i, ocr_file in enumerate(ocr_files, 1):
        print(f"\n[{i}/{len(ocr_files)}] ", end="")
        result = process_ocr_file(ocr_file, output_dir, model, template_path)
        if result:
            results.append(result)

    print(f"\n\nXML generation complete!")
    print(f"Successfully processed: {len(results)}/{len(ocr_files)} files")

    # Save processing summary
    summary_path = output_dir / 'xml_generation_summary.json'
    with open(summary_path, 'w') as f:
        json.dump({
            'total_files': len(ocr_files),
            'successful': len(results),
            'results': results,
            'timestamp': datetime.now().isoformat()
        }, f, indent=2)

    return results

def main():
    import argparse

    parser = argparse.ArgumentParser(description='Convert OCR text to RecipeML XML using Gemini 2.5 Flash')
    parser.add_argument('--ocr-dir', default='data/ocr_output', help='INPUT: Directory containing OCR text files to process')
    parser.add_argument('--output-dir', default='data/xml', help='OUTPUT: Directory where XML files will be saved')
    parser.add_argument('--template', default='templates/xml/recipeml_template.xml', help='XML template file')
    parser.add_argument('--single', help='Process a single OCR file (provide full path to .txt file)')

    args = parser.parse_args()

    template_path = Path(args.template)
    if not template_path.exists():
        print(f"Error: Template file not found: {template_path}")
        sys.exit(1)

    if args.single:
        model = setup_gemini()
        result = process_ocr_file(args.single, args.output_dir, model, template_path)
        if result:
            print(f"\nGenerated XML preview:")
            print("-" * 50)
            with open(result['xml_file'], 'r') as f:
                print(f.read()[:1000] + "...")
    else:
        results = process_all_ocr_files(args.ocr_dir, args.output_dir, template_path)

if __name__ == "__main__":
    main()