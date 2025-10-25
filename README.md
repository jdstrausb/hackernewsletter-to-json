# Hacker Newsletter to JSON

Python scripts for scraping Hacker Newsletter issues and converting them to structured JSON format with AI-powered synopsis generation.

## Prerequisites

### Required System Dependencies

#### Pandoc

This script requires Pandoc to be installed on your system for HTML to Markdown conversion during LLM synopsis generation.

**Installation Instructions**:

- **macOS**:
  ```bash
  brew install pandoc
  ```

- **Ubuntu/Debian**:
  ```bash
  sudo apt-get update
  sudo apt-get install pandoc
  ```

- **Fedora/RHEL**:
  ```bash
  sudo yum install pandoc
  ```

- **Windows**:
  Download and run the installer from https://pandoc.org/installing.html

**Verify Installation**:
```bash
pandoc --version
```

### Python Dependencies

Install Python packages with:
```bash
pip install -r requirements.txt
```

## Configuration

Create a `.env` file in the project directory with your Gemini API key:

```
GEMINI_API_KEY=your_api_key_here
```

Get an API key from [Google AI Studio](https://aistudio.google.com/).

## Usage

### hackernewsletter_to_json.py

Process a Hacker Newsletter issue interactively:

```bash
python hackernewsletter_to_json.py <issue_number>
# or
python hackernewsletter_to_json.py <full_url>
```

**Examples**:
```bash
python hackernewsletter_to_json.py 764
python hackernewsletter_to_json.py https://buttondown.com/hacker-newsletter/archive/hacker-newsletter-764/
```

**Output**: Creates `hacker_newsletter_<issue>_<date>.json` with accepted items.

### fix_hn_comments.py

Retroactively add missing HN_comments links to existing JSON files:

```bash
python fix_hn_comments.py <path_to_json_file>
```

**Output**: Creates `<original_filename>_fixed.json` if any items were updated.

## Features

- **Interactive CLI**: Review, edit, and accept/reject newsletter items
- **AI Synopsis Generation**: Powered by Google's Gemini 2.5 Flash model
- **CSS Selector-Based Content Extraction**: Precisely target article content with Chrome DevTools-compatible selectors
- **Pandoc HTML to Markdown Conversion**: Improved content quality for LLM processing
- **Multiple Retry Options**: Regenerate synopses with different selectors until satisfied
- **Site-Specific Scraping**: Optimized extraction for HackerNews, GitHub, and generic articles
- **Resume Support**: Automatically saves progress and resumes interrupted sessions

## License

See project license file for details.
