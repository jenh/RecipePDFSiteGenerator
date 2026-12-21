#!/usr/bin/env python3
"""
Build script for web frontend
Generates index.html from template using environment variables
"""

import os
import time
from pathlib import Path
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def get_config():
    """Get configuration from environment variables with defaults"""
    return {
        'COLLECTION_TITLE': os.getenv('COLLECTION_TITLE', 'Recipe Collection'),
        'COLLECTION_SUBTITLE': os.getenv('COLLECTION_SUBTITLE', 'A digital archive of cherished recipes'),
        'AUTHOR_NAME': os.getenv('AUTHOR_NAME', 'Family Collection'),
        'COPYRIGHT_HOLDER': os.getenv('COPYRIGHT_HOLDER', 'Family Recipe Collection'),
        'WEBSITE_TITLE': os.getenv('WEBSITE_TITLE', 'Recipes'),
        'WEBSITE_HEADER': os.getenv('WEBSITE_HEADER', 'Recipe Collection'),
        'ASSET_VERSION': os.getenv('ASSET_VERSION', str(int(time.time()))),
    }

def build_frontend():
    """Build the frontend HTML from template"""
    # Get configuration
    config = get_config()

    # Read template
    template_path = Path('web/frontend/index.template.html')
    if not template_path.exists():
        print(f"Error: Template file not found at {template_path}")
        return False

    template_content = template_path.read_text(encoding='utf-8')

    # Replace variables
    html_content = template_content
    for key, value in config.items():
        placeholder = f"{{{{{key}}}}}"
        html_content = html_content.replace(placeholder, value)

    # Write final HTML
    output_path = Path('web/frontend/index.html')
    output_path.write_text(html_content, encoding='utf-8')

    print(f"✓ Built frontend: {output_path}")
    print(f"✓ Using configuration:")
    for key, value in config.items():
        print(f"  {key}: {value}")

    return True

if __name__ == "__main__":
    success = build_frontend()
    if not success:
        exit(1)