#!/usr/bin/env python3
"""
OCR Processing Pipeline for Recipe Photos.
Handles JPG, PNG, WebP, and HEIC files with EXIF auto-rotation and transcribes
them using Gemini (google-genai Interactions API) or any OpenAI-compatible
gateway (e.g. OpenRouter, OpenAI, Ollama, LM Studio).
"""

import argparse
import os
import shutil
import subprocess
import sys
from pathlib import Path

from dotenv import load_dotenv
from PIL import Image, ImageOps

PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from pipeline.llm_client import (
    DEFAULT_GEMINI_MODEL,
    DEFAULT_IMAGE_INPUT_TOKENS,
    LLMClient,
    estimate_text_tokens,
    print_cost_estimate,
)
from pipeline.recipe_utils import find_imagemagick_binary

load_dotenv()

SUPPORTED_EXTENSIONS = {'.jpg', '.jpeg', '.heic', '.png', '.webp'}

OCR_PROMPT = """You are an archivist carefully transcribing a photo of a family recipe card, handwritten note, or newspaper clipping.

Instructions:
1. Transcribe ALL recipe text visible in the image—both handwritten (including cursive) and printed. Do NOT skip secondary recipes, variations, margin notes, or clipped recipes near the edges.
2. Separate distinct recipes or clippings on the same photo with a line containing only `---`.
3. Accuracy and capitalization:
   - Spell clearly legible English and culinary words accurately (do not introduce typos from scanning artifacts or cursive loops, e.g., write "Cheesecake", not "Cheescake").
   - Follow the source's capitalization carefully; do NOT insert random mid-sentence capital letters or drop capitals on titles and sentence starts.
   - Rejoin words split across lines by print hyphens (e.g., "in- / cluded" -> "included").
   - Keep standard fractions cleanly as written (e.g., 1/2, 1/4, 3/4, 1 1/3).
   - Preserve authentic family phrasing and recipe notes verbatim.
4. Handling unclear or cropped text:
   - Mark genuinely unreadable words with [?] and cropped edges with [clipped].
   - Do NOT invent missing words, ingredients, or oven temperatures.
   - Briefly ignore non-recipe background scraps (like upside-down unrelated classified ads) or label them `[unrelated clipping]`.
5. Keep layout clean with clear line breaks between title, ingredients, instructions, and notes.
6. Return ONLY the transcribed text—no commentary, markdown fences, or preamble."""


def setup_directories():
    """Create necessary directories if they don't exist."""
    for dir_path in ('data/processed', 'data/xml', 'data/originals', 'data/ocr_output'):
        Path(dir_path).mkdir(parents=True, exist_ok=True)


def convert_heic_to_jpg(heic_path, output_path):
    """Convert HEIC file to JPG using pillow-heif, heif-convert, or ImageMagick."""
    try:
        import pillow_heif
        pillow_heif.register_heif_opener()
        with Image.open(heic_path) as img:
            ImageOps.exif_transpose(img).convert('RGB').save(output_path, 'JPEG', quality=92)
        return True
    except ImportError:
        pass
    except Exception as e:
        print(f"pillow-heif conversion failed for {heic_path}: {e}")

    heif_bin = shutil.which('heif-convert')
    if heif_bin:
        result = subprocess.run([heif_bin, str(heic_path), str(output_path)], capture_output=True, text=True)
        if result.returncode == 0 and Path(output_path).exists():
            return True

    im_bin = find_imagemagick_binary()
    if not im_bin:
        print(f"Error converting {heic_path}: neither pillow-heif, heif-convert, nor ImageMagick is available.")
        return False

    try:
        result = subprocess.run([im_bin, str(heic_path), str(output_path)], capture_output=True, text=True)
        if result.returncode != 0:
            print(f"Error converting {heic_path}: {result.stderr}")
            return False
        return True
    except Exception as e:
        print(f"Exception converting {heic_path}: {e}")
        return False


def normalize_orientation(image_path, output_path):
    """Apply EXIF auto-rotation and write a clean upright image for OCR."""
    try:
        with Image.open(image_path) as img:
            transposed = ImageOps.exif_transpose(img)
            if Path(output_path).suffix.lower() in ('.jpg', '.jpeg'):
                transposed.convert('RGB').save(output_path, 'JPEG', quality=92)
            else:
                transposed.save(output_path)
        return True
    except Exception as e:
        print(f"Warning: Could not auto-rotate {image_path}: {e}")
        shutil.copy2(image_path, output_path)
        return False


def prepare_working_image(photo_path):
    """Backup original and create an upright processed image for OCR."""
    photo_path = Path(photo_path)
    filename_base = photo_path.stem

    original_backup = Path('data/originals') / photo_path.name
    if not original_backup.exists():
        shutil.copy2(photo_path, original_backup)

    if photo_path.suffix.lower() == '.heic':
        jpg_path = Path('data/processed') / f"{filename_base}.jpg"
        if not jpg_path.exists():
            if not convert_heic_to_jpg(photo_path, jpg_path):
                return None
            normalize_orientation(jpg_path, jpg_path)
        return jpg_path

    working_image = Path('data/processed') / photo_path.name
    if not working_image.exists():
        normalize_orientation(photo_path, working_image)
    return working_image


def extract_text_from_image(image_path, llm_client):
    """Extract text from image using the configured LLM provider."""
    try:
        text = llm_client.transcribe_image(image_path, OCR_PROMPT)
        if not text:
            print(f"No text extracted from {image_path}")
            return None
        return text
    except Exception as e:
        print(f"Error extracting text from {image_path}: {e}")
        return None


def process_single_photo(photo_path, output_dir, llm_client, force=False):
    """Process a single photo through orientation normalization and OCR."""
    photo_path = Path(photo_path)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)
    text_output_path = output_dir / f"{photo_path.stem}.txt"

    if text_output_path.exists() and not force:
        print(f"Skipping already-transcribed: {photo_path.name} (use --force to re-run)")
        return None

    print(f"Processing: {photo_path.name}")
    working_image = prepare_working_image(photo_path)
    if not working_image:
        return None

    extracted_text = extract_text_from_image(working_image, llm_client)
    if not extracted_text:
        print(f"✗ Failed to extract text from: {photo_path.name}")
        return None

    header = (
        f"# OCR Output for: {photo_path.name}\n"
        f"# Original file: {photo_path}\n"
        f"# Processed: {working_image}\n"
        f"# Extracted using: {llm_client.describe()}\n\n"
    )
    text_output_path.write_text(header + extracted_text + '\n', encoding='utf-8')
    print(f"✓ Extracted text saved to: {text_output_path}")

    return {
        'original': str(photo_path),
        'processed_image': str(working_image),
        'text_file': str(text_output_path),
        'text': extracted_text,
    }


def process_all_photos(photos_dir, llm_client, output_dir='data/ocr_output', force=False):
    """Process all supported photos in the directory."""
    photos_dir = Path(photos_dir)
    output_dir = Path(output_dir)
    output_dir.mkdir(parents=True, exist_ok=True)

    photo_files = sorted(
        f for f in photos_dir.iterdir()
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
    )

    if not force:
        pending = [f for f in photo_files if not (output_dir / f"{f.stem}.txt").exists()]
        skipped = len(photo_files) - len(pending)
        if skipped:
            print(f"Skipping {skipped} already-transcribed photo(s) (use --force to re-run).")
        photo_files = pending

    if not photo_files:
        print("No pending photos to transcribe!")
        return []

    print(f"Found {len(photo_files)} photo(s) to process")

    results = []
    for i, photo_file in enumerate(photo_files, 1):
        print(f"\n[{i}/{len(photo_files)}] ", end="")
        result = process_single_photo(photo_file, output_dir, llm_client, force=force)
        if result:
            results.append(result)

    print(f"\n\nProcessing complete! Successfully processed: {len(results)}/{len(photo_files)} photo(s)")
    return results


def process_images_only(photos_dir):
    """Convert HEIC to JPG and auto-rotate without calling any LLM API."""
    photos_dir = Path(photos_dir)
    photo_files = sorted(
        f for f in photos_dir.iterdir()
        if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
    )

    print(f"Found {len(photo_files)} photo(s) to process (images only)")
    processed_count = 0
    for i, photo_file in enumerate(photo_files, 1):
        print(f"\n[{i}/{len(photo_files)}] Processing: {photo_file.name}")
        working = prepare_working_image(photo_file)
        if working:
            print(f"  ✓ Ready: {working}")
            processed_count += 1
        else:
            print(f"  ✗ Failed: {photo_file.name}")

    print(f"\n✓ Image processing complete: {processed_count}/{len(photo_files)} (no API calls made)")
    return processed_count


def main():
    parser = argparse.ArgumentParser(
        description='OCR processing for recipe photos using Gemini or OpenAI-compatible gateways'
    )
    parser.add_argument('--photos-dir', default='photos', help='Directory containing photos')
    parser.add_argument('--output-dir', default='data/ocr_output', help='Directory for OCR .txt output')
    parser.add_argument('--single', help='Process a single photo file')
    parser.add_argument('--images-only', action='store_true', help='Only convert/rotate images, skip OCR calls')
    parser.add_argument('--force', action='store_true', help='Re-run OCR even if output .txt already exists')
    parser.add_argument('--provider', help='LLM provider: gemini (default), openai, or openrouter')
    parser.add_argument('--model', help='Model name override (e.g. gemini-4-hydrogen, gemini-3.5-flash-lite)')
    parser.add_argument('--base-url', help='Base URL for OpenAI-compatible gateway (e.g. https://openrouter.ai/api/v1)')
    parser.add_argument('--thinking-level', choices=['low', 'medium', 'high', 'xhigh'], help='Gemini thinking level (default: low for speed)')
    parser.add_argument('--timeout', type=int, help='Request timeout in seconds (default: 90)')
    parser.add_argument('-v', '--verbose', action='store_true', help='Print detailed request/response debug info')
    parser.add_argument('--estimate-cost', action='store_true', help='Estimate tokens and USD cost without making API calls')
    parser.add_argument('--input-price', type=float, help='Override input price per 1M tokens (USD) for --estimate-cost')
    parser.add_argument('--output-price', type=float, help='Override output price per 1M tokens (USD) for --estimate-cost')

    args = parser.parse_args()
    setup_directories()

    if args.estimate_cost:
        output_dir = Path(args.output_dir)
        if args.single:
            target_files = [Path(args.single)]
        else:
            photos_dir = Path(args.photos_dir)
            all_files = sorted(
                f for f in photos_dir.iterdir()
                if f.is_file() and f.suffix.lower() in SUPPORTED_EXTENSIONS
            )
            target_files = all_files if args.force else [
                f for f in all_files if not (output_dir / f"{f.stem}.txt").exists()
            ]
        prompt_tokens = estimate_text_tokens(OCR_PROMPT)
        estimates = [(f.name, prompt_tokens + DEFAULT_IMAGE_INPUT_TOKENS, 400) for f in target_files]
        model_label = args.model or os.getenv('OPENAI_MODEL') if (args.provider or '').lower() in ('openai', 'openrouter', 'openai-compat') else (args.model or os.getenv('GEMINI_MODEL') or DEFAULT_GEMINI_MODEL)
        print_cost_estimate(
            task_label='Photo OCR Transcription',
            model=model_label,
            file_estimates=estimates,
            input_price=args.input_price,
            output_price=args.output_price,
            extra_note='Assumes ~1,100 input tokens per image and ~400 output tokens per transcribed page.',
        )
        return

    if args.images_only:
        if args.single:
            working = prepare_working_image(args.single)
            print(f"✓ Ready: {working}" if working else "✗ Failed")
            return
        process_images_only(args.photos_dir)
        return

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
        result = process_single_photo(args.single, args.output_dir, llm_client, force=args.force)
        if result:
            print("\nExtracted text preview:")
            print("-" * 50)
            preview = result['text']
            print(preview[:500] + "..." if len(preview) > 500 else preview)
    else:
        results = process_all_photos(args.photos_dir, llm_client, output_dir=args.output_dir, force=args.force)
        summary_path = Path(args.output_dir) / 'processing_summary.txt'
        with open(summary_path, 'w', encoding='utf-8') as f:
            f.write("OCR Processing Summary\n")
            f.write("=====================\n\n")
            f.write(f"Provider: {llm_client.describe()}\n")
            f.write(f"Total photos processed: {len(results)}\n\n")
            for result in results:
                f.write(f"File: {result['original']}\n")
                f.write(f"Text file: {result['text_file']}\n")
                f.write(f"Preview: {result['text'][:100]}...\n\n")


if __name__ == "__main__":
    main()
