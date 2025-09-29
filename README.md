# Granny's Recipe Collection

A complete pipeline to digitize handwritten recipes and create beautiful websites and cookbooks for the family.

## 📖 What This Does

This system takes photos of handwritten recipes and transforms them into:
- **Digital recipes** you can edit and manage
- **A beautiful website** to share with family
- **A PDF cookbook** ready for printing

## 🚀 Quick Start

### Prerequisites

1. **Python 3.9+** with virtual environment support
2. **Google Gemini API key** (for OCR processing)
3. **ImageMagick** (for image processing)
4. **LaTeX** (optional, for PDF generation)

### Installation

1. **Clone and setup:**
   ```bash
   git clone <repository-url>
   cd GrannysRecipes
   python3 -m venv venv
   source venv/bin/activate  # On Windows: venv\Scripts\activate
   pip install -r requirements.txt
   ```

2. **Set up your Gemini API key:**
   ```bash
   export GOOGLE_API_KEY="your-gemini-api-key-here"
   ```
   Get your API key at: https://makersuite.google.com/app/apikey

3. **Add your recipe photos:**
   ```bash
   # Put your JPG and HEIC photos in the photos/ directory
   cp /path/to/your/recipe/photos/* photos/
   ```

### Basic Usage

1. **Process photos to text:**
   ```bash
   source venv/bin/activate
   python pipeline/ocr/process_photos.py
   ```

2. **Convert text to structured recipes:**
   ```bash
   python pipeline/ai/text_to_xml.py
   ```

3. **Launch the web interface:**
   ```bash
   python web/backend/app.py
   ```
   Then open http://localhost:5001 in your browser

4. **Edit and export:**
   - View and edit recipes in the web interface
   - Click "📱 Export Website" for a shareable website
   - Click "📖 Export Book" for a PDF cookbook

## 📁 Directory Structure

```
GrannysRecipes/
├── photos/                    # Put your recipe photos here
├── data/
│   ├── processed/            # Processed images
│   ├── ocr_output/          # Extracted text from photos
│   └── xml/                 # Structured recipe data
├── pipeline/
│   ├── ocr/                 # Photo processing
│   └── ai/                  # AI text conversion
├── web/
│   ├── frontend/            # Recipe management interface
│   └── backend/             # API server
├── exports/
│   ├── website/             # Generated static website
│   └── book/                # Generated cookbook files
└── templates/               # Templates for exports
```

## 🔄 Complete Workflow

### Step 1: Photo Processing
```bash
# Process all photos
python pipeline/ocr/process_photos.py

# Or process a single photo
python pipeline/ocr/process_photos.py --single photos/IMG_0070.jpg
```

### Step 2: AI Conversion
```bash
# Convert all OCR text to XML recipes
python pipeline/ai/text_to_xml.py

# Or convert a single text file
python pipeline/ai/text_to_xml.py --single data/ocr_output/IMG_0070.txt
```

### Step 3: Web Management
```bash
# Start the web server
python web/backend/app.py
```

- View all recipes at http://localhost:5001
- Click recipe cards to view details
- Click recipe photos to enlarge and rotate
- Edit recipes with the "Edit Recipe" button
- Export website and books with the header buttons

### Step 4: Publishing

**Website Export:**
- Creates a complete static website in `exports/website/`
- Upload to GitHub Pages, Netlify, or any web host
- Perfect for family sharing

**Book Export:**
- Generates `cookbook.tex` and `cookbook.pdf`
- Professional layout ready for printing
- See `exports/book/COMPILE_INSTRUCTIONS.md` for PDF compilation help

## 🛠️ Advanced Usage

### Custom Templates

**Recipe XML Template:**
Edit `templates/xml/recipeml_template.xml` to customize recipe structure.

**Website Template:**
Modify templates in `pipeline/export_website.py` for custom website styling.

**Book Template:**
Edit the LaTeX template in `pipeline/export_book.py` for custom book layout.

### Batch Processing

Process multiple photo batches:
```bash
# Process photos from different directories
python pipeline/ocr/process_photos.py --photos-dir /path/to/batch1
python pipeline/ocr/process_photos.py --photos-dir /path/to/batch2
python pipeline/ai/text_to_xml.py
```

### Integration with Existing Collections

If you have existing RecipeML files (like from other family collections):
```bash
# Copy existing XML files to data/xml/
cp /path/to/existing/recipes/*.xml data/xml/
```

## 🔧 Configuration

### API Keys
Set your Google Gemini API key in your environment:
```bash
# In ~/.bashrc or ~/.zshrc
export GOOGLE_API_KEY="your-key-here"

# Or create a .env file (not committed to git)
echo "GOOGLE_API_KEY=your-key-here" > .env
```

### Custom Output Directories
```bash
# Custom output locations
python pipeline/ai/text_to_xml.py --output-dir /custom/path
python pipeline/export_website.py --output /custom/website/path
python pipeline/export_book.py --output /custom/book/path
```

## 📱 Mobile-Friendly Features

- **Responsive design** works on phones and tablets
- **Photo enlargement** with pinch-to-zoom
- **Rotation controls** for photos taken at angles
- **Print-friendly** recipe pages

## 🎨 Customization

### Website Styling
Edit `web/frontend/index.html` and `app.js` to customize the web interface.

### Book Layout
Modify the LaTeX template in `pipeline/export_book.py` for:
- Different page sizes
- Custom fonts
- Alternative layouts
- Branding/family names

### Recipe Categories
Add categories to recipes in the web interface - they'll appear in exports automatically.

## 🔍 Troubleshooting

### Common Issues

**"Module not found" errors:**
```bash
source venv/bin/activate
pip install -r requirements.txt
```

**OCR not working:**
- Check your GOOGLE_API_KEY is set correctly
- Ensure you have internet connection
- Verify API key has Gemini access enabled

**Web interface not loading:**
- Check Flask is running on port 5001
- Try http://localhost:5001 instead of http://localhost:5000
- Check console for JavaScript errors

**PDF compilation fails:**
- LaTeX installation required for PDF generation
- Upload cookbook.tex to Overleaf.com for online compilation
- See `exports/book/COMPILE_INSTRUCTIONS.md`

**Images not showing:**
- Ensure photos are in correct directories
- Check file permissions
- HEIC files are converted automatically

### Getting Help

1. Check the console output for detailed error messages
2. Verify all prerequisites are installed
3. Ensure API keys are correctly configured
4. Try processing a single recipe first to test the pipeline

## 🚀 Sharing with Family

### GitHub Setup
```bash
git init
git add .
git commit -m "Initial family recipe collection"
git remote add origin https://github.com/yourusername/family-recipes.git
git push -u origin main
```

### Family Collaboration
- Family members can clone the repository
- Add their own photos to the `photos/` directory
- Process them through the pipeline
- Export updated websites and cookbooks

## 📄 License

This project is for family use. Feel free to adapt it for your own family recipe collections!

## 🙏 Acknowledgments

- Built with Google Gemini 2.5 Flash for excellent handwriting recognition
- Uses RecipeML format for structured recipe data
- LaTeX for professional cookbook typesetting
- Flask and vanilla JavaScript for the web interface

---

*Made with ❤️ for preserving family culinary traditions*