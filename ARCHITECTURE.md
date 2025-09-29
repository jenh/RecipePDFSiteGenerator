# Granny's Recipes - System Architecture

## Overview
A pipeline system to convert handwritten recipe photos to structured XML (RecipeML), with web interface for management and export capabilities for both website and physical book publication.

## Components

### 1. Input Layer
- **Photo Sources**: JPG and HEIC files from `photos/` directory (78 recipes)
- **Existing XML**: Integration with RecipeML from SniderFamilyRecipes
- **Manual Entry**: Web interface for adding new recipes

### 2. Processing Pipeline
```
Photos → OCR → AI Processing → RecipeML XML → Database → Outputs
```

#### OCR Pipeline
- HEIC to JPG conversion (using `heif-convert` or similar)
- Text extraction using Tesseract OCR or cloud OCR service
- Image preprocessing for better OCR accuracy

#### AI Processing
- Convert extracted text to structured data
- Parse ingredients, instructions, metadata
- Generate RecipeML-compliant XML
- Handle handwriting variations and corrections

### 3. Data Layer
- **XML Storage**: RecipeML format for each recipe
- **Database**: SQLite/PostgreSQL for web interface
- **File Structure**:
  ```
  data/
  ├── xml/           # Individual RecipeML files
  ├── processed/     # Processed photos
  └── originals/     # Backup of original photos
  ```

### 4. Management Interface (Web)
- Recipe CRUD operations
- Photo upload and re-processing
- XML editing with validation
- Preview functionality
- Batch operations for family collaboration

### 5. Export Engines

#### Website Export
- Static site generator (Next.js/Gatsby)
- Search and filter functionality
- Responsive design for mobile
- Print-friendly recipe pages

#### Book Export
- LaTeX/XeLaTeX for professional typesetting
- PDF generation for print-on-demand
- Custom styling and layout
- Index and categorization

## Technology Stack

### Core Pipeline
- **Language**: Python (OCR, AI processing)
- **OCR**: Tesseract OCR + preprocessing
- **AI**: OpenAI API or local LLM for text structuring
- **XML**: lxml for RecipeML parsing/generation

### Web Interface
- **Frontend**: React/Next.js
- **Backend**: Node.js/Express or Python Flask
- **Database**: SQLite (development) / PostgreSQL (production)

### Export Systems
- **Website**: Next.js static export
- **Book**: LaTeX with custom templates
- **PDF**: pdflatex or XeLaTeX

## Data Flow

1. **Photo Ingestion**: Batch process photos through OCR pipeline
2. **AI Structuring**: Convert OCR text to RecipeML XML
3. **Quality Review**: Web interface for corrections and enhancements
4. **Database Sync**: Import XML into database for web interface
5. **Export Generation**: Generate website and book outputs

## File Structure
```
GrannysRecipes/
├── photos/                 # Original recipe photos
├── pipeline/               # Processing scripts
│   ├── ocr/               # OCR processing
│   ├── ai/                # AI text structuring
│   └── converters/        # Format converters
├── data/
│   ├── xml/               # RecipeML files
│   ├── processed/         # Processed images
│   └── database/          # SQLite files
├── web/                   # Web interface
│   ├── frontend/          # React app
│   └── backend/           # API server
├── exports/
│   ├── website/           # Generated static site
│   └── book/              # LaTeX and PDF files
└── templates/             # Export templates
```

## Integration Points

### RecipeML Compatibility
- Ensure compatibility with existing SniderFamilyRecipes XML
- Support for merging recipe collections
- Maintain schema consistency

### Collaboration Features
- Git-based versioning for XML files
- Web interface for family member contributions
- Review and approval workflow

## Deployment Options

### Local Development
- All components running locally
- SQLite database
- Local file storage

### Production
- Web interface deployed to Vercel/Netlify
- Database hosted on cloud (PostgreSQL)
- Static assets on CDN
- CI/CD for automated exports