# Example Recipe Pack (Copyright-Free Demo)

This folder contains a completely synthetic demo recipe card (*Brown Butter Shortbread Cookies*) so anyone cloning the repository can try the pipeline end-to-end without private family data.

## Contents

- `photos/shortbread_cookies.jpg` — Synthetic handwritten-style recipe card photo (see [../credits.md](../credits.md))
- `data/ocr_output/shortbread_cookies.txt` — Matching OCR transcript
- `data/xml/shortbread_cookies.xml` — Validated RecipeML XML
- `demo-book/cookbook.pdf` — Sample single-page PDF cookbook rendered with `pipeline/export_book.py`
- `demo-website/` — Sample static website rendered with `pipeline/export_website.py`

## Try it locally

```bash
# Copy the example into your local (gitignored) working folders
cp examples/photos/shortbread_cookies.jpg photos/
cp examples/data/ocr_output/shortbread_cookies.txt data/ocr_output/
cp examples/data/xml/shortbread_cookies.xml data/xml/

# Launch the web app
python web/build_frontend.py
python web/backend/app.py
```

Or test OCR and XML conversion on just the sample card:

```bash
python pipeline/ocr/process_photos.py --single examples/photos/shortbread_cookies.jpg --output-dir /tmp/demo_ocr --verbose
python pipeline/ai/text_to_xml.py --single examples/data/ocr_output/shortbread_cookies.txt --output-dir /tmp/demo_xml --verbose
```
