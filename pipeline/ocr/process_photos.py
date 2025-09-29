#!/usr/bin/env python3
"""
OCR Processing Pipeline for Recipe Photos
Handles JPG and HEIC files, converts to text using Gemini 2.5 Flash vision model
"""

import os
import sys
import subprocess
import shutil
import base64
from pathlib import Path
import argparse
from PIL import Image
import google.generativeai as genai

def setup_directories():
    """Create necessary directories if they don't exist"""
    dirs = [
        'data/processed',
        'data/xml',
        'data/originals',
        'data/ocr_output'
    ]
    for dir_path in dirs:
        Path(dir_path).mkdir(parents=True, exist_ok=True)

def convert_heic_to_jpg(heic_path, output_path):
    """Convert HEIC file to JPG using ImageMagick"""
    try:
        cmd = ['convert', str(heic_path), str(output_path)]
        result = subprocess.run(cmd, capture_output=True, text=True)
        if result.returncode != 0:
            print(f"Error converting {heic_path}: {result.stderr}")
            return False
        return True
    except Exception as e:
        print(f"Exception converting {heic_path}: {e}")
        return False

def setup_gemini():
    """Initialize Gemini AI model"""
    api_key = os.getenv('GOOGLE_API_KEY')
    if not api_key:
        print("Error: GOOGLE_API_KEY environment variable not set")
        print("Please set your Gemini API key: export GOOGLE_API_KEY='your-key-here'")
        sys.exit(1)

    genai.configure(api_key=api_key)
    return genai.GenerativeModel('gemini-2.5-flash')

def encode_image(image_path):
    """Encode image to base64 for Gemini API"""
    try:
        with open(image_path, "rb") as image_file:
            return base64.b64encode(image_file.read()).decode('utf-8')
    except Exception as e:
        print(f"Error encoding image {image_path}: {e}")
        return None

def extract_text_from_image(image_path, model):
    """Extract text from image using Gemini 2.5 Flash vision model"""
    try:
        # Open image
        image = Image.open(image_path)

        # Create prompt for recipe text extraction
        prompt = """
        Please extract ALL text from this handwritten recipe image.

        Instructions:
        1. Read ALL handwritten text carefully, including cursive writing
        2. Preserve the original formatting and line breaks where possible
        3. Include recipe title, ingredients, instructions, and any notes
        4. If text is unclear, make your best guess and indicate uncertainty with [?]
        5. Preserve original spelling and abbreviations
        6. Don't add your own interpretation - just transcribe what you see

        Return only the transcribed text, nothing else.
        """

        # Generate content
        response = model.generate_content([prompt, image])

        if response.text:
            return response.text.strip()
        else:
            print(f"No text extracted from {image_path}")
            return None

    except Exception as e:
        print(f"Error extracting text from {image_path}: {e}")
        return None

def process_single_photo(photo_path, output_dir, model):
    """Process a single photo through the OCR pipeline"""
    photo_path = Path(photo_path)
    filename_base = photo_path.stem

    print(f"Processing: {photo_path.name}")

    # Copy original to backup
    original_backup = Path('data/originals') / photo_path.name
    if not original_backup.exists():
        shutil.copy2(photo_path, original_backup)

    # Convert HEIC to JPG if necessary
    if photo_path.suffix.lower() == '.heic':
        jpg_path = Path('data/processed') / f"{filename_base}.jpg"
        if not convert_heic_to_jpg(photo_path, jpg_path):
            return None
        working_image = jpg_path
    else:
        # Copy JPG to processed directory
        working_image = Path('data/processed') / photo_path.name
        if not working_image.exists():
            shutil.copy2(photo_path, working_image)

    # Extract text using Gemini
    extracted_text = extract_text_from_image(working_image, model)
    if extracted_text:
        # Save OCR output
        text_output_path = Path('data/ocr_output') / f"{filename_base}.txt"
        with open(text_output_path, 'w', encoding='utf-8') as f:
            f.write(f"# OCR Output for: {photo_path.name}\n")
            f.write(f"# Original file: {photo_path}\n")
            f.write(f"# Processed: {working_image}\n")
            f.write(f"# Extracted using: Gemini 2.5 Flash\n\n")
            f.write(extracted_text)

        print(f"✓ Extracted text saved to: {text_output_path}")
        return {
            'original': str(photo_path),
            'processed_image': str(working_image),
            'text_file': str(text_output_path),
            'text': extracted_text
        }
    else:
        print(f"✗ Failed to extract text from: {photo_path.name}")
        return None

def process_all_photos(photos_dir, model):
    """Process all photos in the directory"""
    photos_dir = Path(photos_dir)

    # Find all photo files
    photo_extensions = {'.jpg', '.jpeg', '.heic', '.png'}
    photo_files = [f for f in photos_dir.iterdir()
                   if f.is_file() and f.suffix.lower() in photo_extensions]

    print(f"Found {len(photo_files)} photos to process")

    results = []
    for i, photo_file in enumerate(photo_files, 1):
        print(f"\n[{i}/{len(photo_files)}] ", end="")
        result = process_single_photo(photo_file, 'data/ocr_output', model)
        if result:
            results.append(result)

    print(f"\n\nProcessing complete!")
    print(f"Successfully processed: {len(results)}/{len(photo_files)} photos")

    return results

def main():
    parser = argparse.ArgumentParser(description='OCR processing for recipe photos using Gemini 2.5 Flash')
    parser.add_argument('--photos-dir', default='photos', help='Directory containing photos')
    parser.add_argument('--single', help='Process a single photo file')

    args = parser.parse_args()

    # Setup directories
    setup_directories()

    # Initialize Gemini model
    print("Initializing Gemini 2.5 Flash model...")
    model = setup_gemini()

    if args.single:
        result = process_single_photo(args.single, 'data/ocr_output', model)
        if result:
            print(f"\nExtracted text preview:")
            print("-" * 50)
            print(result['text'][:500] + "..." if len(result['text']) > 500 else result['text'])
    else:
        results = process_all_photos(args.photos_dir, model)

        # Save processing summary
        summary_path = Path('data/ocr_output/processing_summary.txt')
        with open(summary_path, 'w') as f:
            f.write(f"OCR Processing Summary\n")
            f.write(f"=====================\n\n")
            f.write(f"Model: Gemini 2.5 Flash\n")
            f.write(f"Total photos processed: {len(results)}\n\n")
            for result in results:
                f.write(f"File: {result['original']}\n")
                f.write(f"Text file: {result['text_file']}\n")
                f.write(f"Preview: {result['text'][:100]}...\n\n")

if __name__ == "__main__":
    main()