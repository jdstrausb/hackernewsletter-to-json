# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Overview

This repository contains Python scripts for scraping Hacker Newsletter issues and converting them to structured JSON format. The main script provides an interactive CLI for reviewing, editing, and accepting newsletter items, with AI-powered synopsis generation using Google's Gemini API.

## Environment Setup

1. Install dependencies:
   ```bash
   pip install -r requirements.txt
   ```

2. Configure Gemini API key in `.env`:
   ```
   GEMINI_API_KEY=your_api_key_here
   ```

3. Install Pandoc (required for HTML to Markdown conversion):
   - **macOS**: `brew install pandoc`
   - **Ubuntu/Debian**: `sudo apt-get install pandoc`
   - **Fedora/RHEL**: `sudo yum install pandoc`
   - **Windows**: Download from https://pandoc.org/installing.html

## Main Scripts

### hackernewsletter_to_json.py

Primary script for processing newsletter issues interactively.

**Usage:**
```bash
python hackernewsletter_to_json.py <issue_number>
# or
python hackernewsletter_to_json.py <full_url>
```

**Examples:**
```bash
python hackernewsletter_to_json.py 764
python hackernewsletter_to_json.py https://buttondown.com/hacker-newsletter/archive/hacker-newsletter-764/
```

**Output:** Creates `hacker_newsletter_<issue>_<date>.json` with accepted items.

### fix_hn_comments.py

Utility script to retroactively add missing HN_comments links to existing JSON files by re-fetching the original newsletter HTML.

**Usage:**
```bash
python fix_hn_comments.py <path_to_json_file>
```

**Output:** Creates `<original_filename>_fixed.json` if any items were updated.

## Architecture

### Main Processing Flow (hackernewsletter_to_json.py)

1. **Newsletter Fetching** (`get_newsletter_content`): Downloads HTML from buttondown.com
2. **Link Processing** (`process_links`): Iterates through sections (excluding "sponsor" and "classifieds")
3. **Article Scraping**: Fetches each linked article with site-specific extraction logic:
   - **HackerNews items**: Extracts title from `.fatitem .titleline` and synopsis from `.toptext`
   - **GitHub repos**: Extracts title from README h1 and synopsis from About section or first paragraph
   - **Generic articles**: Uses h1 for title and first paragraph for synopsis (sets `is_generic_article=True`)

4. **Interactive Review Loop**: For each item, user can:
   - `y`: Accept item as-is
   - `n`: Reject item
   - `v`: View article in browser and edit title/synopsis (via CSS selector or pasted text)
   - `g`: Generate AI synopsis (only for generic articles)

5. **AI Synopsis Generation** (`get_llm_synopsis`):
   - Extracts main body text using `extract_main_body_text`
   - If extraction fails, offers browser view + CSS selector input workflow with Pandoc conversion
   - Sends to Gemini 2.5 Flash for summarization
   - User can set, accept, reject, retry with different selector, or further edit the generated synopsis
   - **Selector-based retry**: After LLM generates synopsis, user can choose `[r]etry with selector` option:
     - Provide CSS selector to target specific article content
     - Extracted HTML is converted to Markdown via Pandoc
     - Markdown content is sent to Gemini for re-generation
     - User can paste HTML manually if selector fails
     - Unlimited retry attempts supported

### Data Structure

Output JSON contains items with:
- `id`: Zero-padded sequential number (e.g., "01", "02")
- `title`: Article title
- `body`: Synopsis/description
- `source`: Clean URL (stripped of query parameters and trailing slashes)
- `tag`: Section-based tag (e.g., "hackernewsletter-favorites", "hackernewsletter-deep-dives")
- `HN_comments`: HackerNews discussion link (omitted if source is already HN)

### Content Container Detection

The scripts use a hierarchical fallback strategy to find main article content:
1. Semantic HTML tags (`<main>`, `<article>`)
2. ARIA roles (`role="main"`, `role="article"`)
3. Parent div of first `<h1>`
4. Fallback to `<body>`

Implemented in `find_main_content_container` and used throughout for consistent content extraction.

### Comments Link Extraction

HN comments links are parsed from newsletter HTML using CSS selector `a:-soup-contains('comments')` within the same `<p>` tag as the article link. The full buttondown URL is converted to clean HN format: `https://news.ycombinator.com/item?id=<id>`.

## Key Implementation Notes

- **Site-specific scraping**: Three distinct extraction paths (HN/GitHub/generic) with fallbacks
- **URL cleaning**: Removes query parameters and trailing slashes from source URLs
- **Section filtering**: Automatically skips "sponsor" and "classifieds" sections
- **Error handling**: Continues processing on individual link failures (timeout=10s per request)
- **Gemini integration**: Uses `gemini-2.5-flash` model with single-line response formatting
- **Interactive editing**: Browser integration via `webbrowser.open()` for manual verification
- **Pandoc integration**: HTML content converted to Markdown before LLM processing for improved synopsis quality
- **Flexible selector input**: Accepts selectors with or without quotes, compatible with Chrome DevTools copy function
- **CSS selector retry workflow**: Three integration points (post-LLM menu, initial scraping failure, view/edit menu)
