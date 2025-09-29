# Compiling the Cookbook PDF

## Option 1: Install Full LaTeX (Recommended)

**Mac:**
```bash
brew install --cask mactex
```

**Linux:**
```bash
sudo apt-get install texlive-full
```

Then compile:
```bash
cd exports/book
pdflatex cookbook.tex
pdflatex cookbook.tex  # Run twice for cross-references
```

## Option 2: Use Online LaTeX Compiler

1. Upload `cookbook.tex` and the `photos/` folder to [Overleaf](https://www.overleaf.com)
2. Compile online (all packages are pre-installed)
3. Download the resulting PDF

## Option 3: Simple Compilation (Your Current Setup)

Your current LaTeX installation might be missing some packages. Try:

```bash
cd exports/book
latex cookbook.tex
latex cookbook.tex
dvips cookbook.dvi -o cookbook.ps
ps2pdf cookbook.ps cookbook.pdf
```

If you get errors about missing packages, you can install them:
```bash
# On Mac with BasicTeX:
sudo tlmgr install tcolorbox enumitem multicol wrapfig booktabs xcolor etoolbox

# On Linux:
sudo apt-get install texlive-latex-extra texlive-fonts-recommended
```

## Option 4: Print Shop

Send the `cookbook.tex` file and `photos/` folder to a local print shop - they usually have professional LaTeX setups and can compile it for you.

## Troubleshooting

**Missing images:** Make sure the `photos/` directory is in the same folder as `cookbook.tex`

**Font errors:** The template uses standard fonts that should be available in most LaTeX installations

**Package errors:** Install missing packages using your LaTeX package manager (`tlmgr` on Mac, `apt-get` on Linux)