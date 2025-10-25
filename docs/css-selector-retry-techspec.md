# CSS Selector-Based LLM Synopsis Retry - Technical Specification

## Document Overview

This technical specification provides implementation guidance for adding CSS selector-based LLM synopsis retry functionality to hackernewsletter_to_json.py. The feature enables users to precisely target article content using CSS selectors, convert the extracted HTML to Markdown via Pandoc, and regenerate LLM synopses with improved content quality.

**Target File**: [hackernewsletter_to_json.py](../hackernewsletter_to_json.py)

## Architecture Overview

### Current State Analysis

The script currently has three main workflows where LLM synopsis generation occurs:

1. **Post-LLM Generation Menu** (lines 588-617): After `get_llm_synopsis()` generates a synopsis for generic articles, users can choose `[s]et`, `[y]es`, `[n]o`, or `[v]iew/edit`
2. **Initial Scraping Failure** (lines 537-579): When `extract_main_body_text()` fails, users can view the page and provide a CSS selector - but this only extracts text, not converting to Markdown or re-running LLM
3. **View/Edit Workflow** (lines 619-640): Users can manually edit title and synopsis using `handle_field_edit()` function

### Proposed Architecture Changes

The implementation introduces a unified CSS selector-based retry mechanism that:

1. Accepts CSS selectors with flexible input formatting (quoted or unquoted)
2. Validates selector syntax using BeautifulSoup
3. Extracts HTML content matching the selector
4. Converts HTML to Markdown using Pandoc subprocess
5. Passes Markdown content to `get_llm_synopsis()` for regeneration
6. Presents results in a consistent retry loop

### Key Integration Points

- **Line 592**: Post-LLM menu prompt - add `[r]etry with selector` option
- **Lines 537-579**: Initial scraping failure workflow - enhance with Pandoc conversion
- **Lines 623-638**: View/edit menu - add CSS selector option alongside existing paste/edit options
- **Line 305**: `get_llm_synopsis()` - already accepts arbitrary text, no changes needed
- **Line 193**: `validate_css_selector()` - already exists, can be reused

## Implementation Plan

### Phase 1: Core Infrastructure Functions

#### Step 1.1: Add Pandoc Dependency Check

**Location**: After line 29 (after Gemini API configuration)

**Implementation Details**:
- Create new function `check_pandoc_installed()` that verifies Pandoc is available
- Use `subprocess.run(['pandoc', '--version'], ...)` to check installation
- If not installed, print error message with OS-specific installation instructions:
  - macOS: `brew install pandoc`
  - Linux: `sudo apt-get install pandoc` or `sudo yum install pandoc`
  - Windows: Download from https://pandoc.org/installing.html
- Call this function in `__main__` section after line 738 (after issue details extraction)
- Exit gracefully with `sys.exit(1)` if Pandoc not found

**Required Imports**:
- Add `import subprocess` at top of file (after line 10)
- Add `import shlex` at top of file (for safe command construction)

#### Step 1.2: Implement CSS Selector Input Normalizer

**Location**: After line 218 (after `validate_css_selector()` function)

**Function Signature**: `normalize_selector_input(raw_input: str) -> str`

**Implementation Details**:
- Accept raw user input string
- Strip leading and trailing whitespace
- Check if input starts and ends with matching quotes (single or double)
- If quoted, remove outer quotes and return inner content
- If not quoted, return the stripped input as-is
- Handle edge cases: empty string after stripping should return empty string

**Example Transformations**:
- Input: `  #article > div.content  ` → Output: `#article > div.content`
- Input: `"#article > div.content"` → Output: `#article > div.content`
- Input: `'main article.post'` → Output: `main article.post`
- Input: `article > div:first-child` → Output: `article > div:first-child`

#### Step 1.3: Implement HTML to Markdown Converter

**Location**: After normalize_selector_input() function

**Function Signature**: `convert_html_to_markdown(html_content: str) -> tuple[Optional[str], Optional[str]]`

**Return Value**: Tuple of (markdown_string, error_message)
- Success: (markdown_string, None)
- Failure: (None, error_message)

**Implementation Details**:
- Accept HTML string as input
- Use `subprocess.run()` with `stdin=subprocess.PIPE` to pipe HTML to Pandoc
- Command: `['pandoc', '-f', 'html', '-t', 'markdown']`
- Pass `html_content.encode('utf-8')` as input via stdin
- Set `capture_output=True` to capture both stdout and stderr
- Set `timeout=30` to prevent hanging
- Check return code:
  - If 0: decode stdout to string, check if empty
  - If empty: return (None, "Pandoc returned empty content")
  - If non-empty: return (markdown_string, None)
  - If non-zero: return (None, f"Pandoc error: {stderr}")
- Handle exceptions:
  - `FileNotFoundError`: This shouldn't occur due to startup check, but handle gracefully
  - `subprocess.TimeoutExpired`: return (None, "Pandoc conversion timed out")
  - Other exceptions: return (None, f"Unexpected error: {str(e)}")

**Error Handling Philosophy**:
- Never raise exceptions - always return tuple with error message
- Let calling code decide how to present errors to user

#### Step 1.4: Implement CSS Selector-Based HTML Extractor

**Location**: After convert_html_to_markdown() function

**Function Signature**: `extract_content_with_selector(html_content: str, css_selector: str) -> tuple[Optional[str], Optional[str]]`

**Return Value**: Tuple of (extracted_html, error_message)
- Success: (html_string, None)
- Invalid selector: (None, error_message)
- No match: (None, "Selector matched no elements")

**Implementation Details**:
- Accept HTML string and CSS selector as inputs
- First normalize the selector using `normalize_selector_input()`
- Validate normalized selector using existing `validate_css_selector()` function
- If validation fails, return (None, validation_error_message)
- Parse HTML with BeautifulSoup: `BeautifulSoup(html_content, "html.parser")`
- Use `soup.select_one(css_selector)` to find first matching element
- If no match: return (None, "Selector matched no elements")
- If match found:
  - Use `str(element)` to get HTML string including all child nodes
  - Return (html_string, None)

**Design Rationale**:
- Use `select_one()` instead of `select()` to always get first match (matches PRD requirement)
- Return HTML string (not text) because it needs to go through Pandoc conversion
- Consistent tuple return pattern matches `convert_html_to_markdown()`

#### Step 1.5: Implement Orchestration Function for Selector-Based Retry

**Location**: After extract_content_with_selector() function

**Function Signature**: `retry_synopsis_with_selector(article_soup: BeautifulSoup, response_html: str, article_url: str) -> Optional[str]`

**Parameters**:
- `article_soup`: BeautifulSoup object (for potential fallback extraction)
- `response_html`: Raw HTML string from requests response
- `article_url`: Article URL (for displaying to user and opening in browser)

**Return Value**:
- New synopsis string if successful
- None if user cancels or process fails

**Implementation Details**:

This function orchestrates the complete selector-based retry workflow:

1. **Prompt for CSS Selector**:
   - Display: `Enter CSS selector (e.g., #article > div.content):`
   - Read user input with `input()`
   - If empty input, return None (user cancels)

2. **Validate and Extract**:
   - Call `extract_content_with_selector(response_html, user_input)`
   - If extraction fails (returns None):
     - Print error message from tuple
     - Jump to "Manual HTML Paste Fallback" step below

3. **Convert to Markdown**:
   - Print: `[*] Extracting content with selector...`
   - Print: `[+] Content extracted successfully`
   - Print: `[*] Converting HTML to Markdown...`
   - Call `convert_html_to_markdown(extracted_html)`
   - If conversion fails (returns None):
     - Print error message from tuple
     - Jump to "Manual HTML Paste Fallback" step below
   - If conversion returns empty string:
     - Print: `[!] Warning: Pandoc returned empty content`
     - Jump to "Manual HTML Paste Fallback" step below
   - Print: `[+] Markdown conversion complete`

4. **Generate LLM Synopsis**:
   - Print: `[*] Fetching LLM synopsis from selector-based content...`
   - Call `get_llm_synopsis(markdown_content)`
   - If LLM fails (returns None):
     - Print: `[!] Failed to generate synopsis from LLM`
     - Return None
   - Return the generated synopsis string

5. **Manual HTML Paste Fallback** (jump target from steps 2-3):
   - Print: `[*] Please paste HTML content manually (or press Enter to skip):`
   - Read user input with `input()`
   - If empty, return None (user skips)
   - If user pastes content:
     - Call `convert_html_to_markdown(pasted_html)`
     - If conversion fails, print error and return None
     - If empty output, print warning and return None
     - Otherwise, proceed to "Generate LLM Synopsis" step with markdown content

**Error Recovery Philosophy**:
- Every failure point offers manual HTML paste as fallback
- User can always press Enter to cancel and return to previous menu
- No infinite loops - one attempt at selector, one attempt at manual paste

### Phase 2: Integration into Post-LLM Generation Menu

#### Step 2.1: Modify Post-LLM Synopsis Menu Prompt

**Location**: Line 592 in `process_links()` function

**Current Code**:
```
sub_choice = input("Action? ([s]et, [y]es, [n]o, [v]iew/edit): ").lower()
```

**Modification**:
Change prompt string to include retry option:
```
sub_choice = input("Action? ([s]et, [y]es, [n]o, [v]iew/edit, [r]etry with selector): ").lower()
```

#### Step 2.2: Add Retry Handler in Post-LLM Menu Logic

**Location**: After line 614 (inside the `while True` loop that starts at line 588)

**Implementation Details**:

Insert new conditional branch after the `elif sub_choice in ['n', 'v']:` block (before line 613):

```
elif sub_choice == 'r':
    # Handle retry with selector
```

**Branch Logic**:
1. Call `retry_synopsis_with_selector(article_soup, page_content, article_url)`
2. Store result in variable `retry_synopsis`
3. If `retry_synopsis` is None:
   - Print: `[*] Retry canceled. Returning to menu.`
   - Continue the while loop (return to menu)
4. If `retry_synopsis` is not None:
   - Update `llm_synopsis` variable to `retry_synopsis`
   - Continue the while loop (display new synopsis with same menu)

**Key Design Points**:
- The `page_content` variable exists at line 489 (response.text from article fetch)
- The `article_soup` variable exists at line 490 (BeautifulSoup parsing)
- Both variables are accessible within the `process_links()` function scope
- Don't break out of loop - let user review new synopsis with full menu options
- User can retry multiple times with different selectors

#### Step 2.3: Update Invalid Choice Handler

**Location**: Line 614

**Current Code**:
```
else:
    print("[!] Invalid choice. Please enter s, y, n, or v.")
```

**Modification**:
Update error message to include new option:
```
else:
    print("[!] Invalid choice. Please enter s, y, n, v, or r.")
```

### Phase 3: Integration into Initial Scraping Failure Scenario

#### Step 3.1: Analyze Current Initial Scraping Failure Flow

**Location**: Lines 537-579 in `process_links()` function

**Current Behavior**:
- When `extract_main_body_text()` returns None or empty, user can:
  - Choose `[v]` to view page and provide CSS selector
  - Selector extracts text directly with `.get_text()`
  - Text is assigned to `main_text` variable
  - Flow continues to `get_llm_synopsis(main_text)` at line 582
- This workflow does NOT use Pandoc conversion

**Integration Strategy**:
Enhance this existing workflow to use Pandoc conversion when selector is provided.

#### Step 3.2: Modify Selector-Based Extraction in Initial Scraping Failure

**Location**: Lines 556-570 (inside the selector handling block)

**Current Code Pattern**:
```
container = article_soup.select_one(user_selector)
if container:
    main_text = container.get_text(separator=' ', strip=True)
```

**Modification Strategy**:

Replace the text extraction with HTML extraction and Pandoc conversion:

1. After successful selector validation (line 553), before attempting extraction:
   - Store `page_content` (raw HTML) for extraction

2. Replace lines 556-562 with:
   - Print: `[*] Attempting to extract content with selector...`
   - Call `extract_content_with_selector(page_content, user_selector)`
   - Store result as `(extracted_html, error_msg)`
   - If error_msg is not None:
     - Print: `[!] {error_msg}`
     - Continue to line 566 (returns to main prompt)

3. After successful extraction:
   - Print: `[+] Content extracted successfully`
   - Print: `[*] Converting HTML to Markdown...`
   - Call `convert_html_to_markdown(extracted_html)`
   - Store result as `(markdown_content, error_msg)`
   - If error_msg is not None:
     - Print: `[!] {error_msg}`
     - Offer manual HTML paste fallback (see Step 3.3)
   - If markdown_content is empty string:
     - Print: `[!] Warning: Pandoc returned empty content`
     - Offer manual HTML paste fallback (see Step 3.3)

4. After successful conversion:
   - Print: `[+] Markdown conversion complete`
   - Assign `main_text = markdown_content`
   - Continue to existing line 563 flow

#### Step 3.3: Add Manual HTML Paste Fallback to Initial Scraping Failure

**Location**: Insert after failed Pandoc conversion in Step 3.2

**Implementation Details**:

When Pandoc conversion fails or returns empty:

1. Print: `[*] Would you like to paste HTML content manually? (y/n): `
2. Read user input
3. If user enters 'y':
   - Print: `[*] Paste HTML content and press Enter (then Ctrl+D or Ctrl+Z):`
   - Read multiline input using `sys.stdin.read()` or multiple `input()` calls until empty line
   - Call `convert_html_to_markdown(pasted_html)`
   - If successful, assign `main_text = markdown_content` and continue
   - If fails, print error and continue to line 566 (returns to main prompt)
4. If user enters 'n' or anything else:
   - Print: `[*] Returning to main prompt.`
   - Continue to line 566 (returns to main prompt)

**Design Note**:
For simplicity, multiline input can be achieved by:
- Prompting user to paste content and press Enter
- Reading single line with `input()`
- This works for single-line HTML snippets
- More complex multiline input can be added in future enhancement

### Phase 4: Integration into View/Edit Workflow

#### Step 4.1: Analyze Current View/Edit Workflow

**Location**: Lines 619-640 in `process_links()` function

**Current Behavior**:
- User selects `v` to view and edit
- Browser opens with article URL
- Edit menu displays three options:
  1. Edit Title
  2. Edit Synopsis
  3. Back to accept/reject prompt
- `handle_field_edit()` function (lines 331-381) handles field editing
- Within `handle_field_edit()`, user can paste text or use CSS selector
- CSS selector extraction uses `.get_text()` - no Pandoc conversion

**Integration Strategy**:
Add new menu option "Generate synopsis with CSS selector" that triggers the selector-based retry workflow.

#### Step 4.2: Add New Menu Option to View/Edit Menu

**Location**: Line 627 in `process_links()` function

**Current Menu Display**:
```
print("\n--- Edit Menu ---")
print(f"  [1] Edit Title")
print(f"  [2] Edit Synopsis")
print(f"  [b] Back to accept/reject prompt")
```

**Modification**:
Add new option after line 627:
```
print("\n--- Edit Menu ---")
print(f"  [1] Edit Title")
print(f"  [2] Edit Synopsis")
print(f"  [3] Generate synopsis with CSS selector")
print(f"  [b] Back to accept/reject prompt")
```

#### Step 4.3: Add Handler for New Menu Option

**Location**: After line 633 (after elif edit_choice == '2' block)

**Implementation Details**:

Insert new conditional branch:

```
elif edit_choice == '3':
    # Handle synopsis generation with CSS selector
```

**Branch Logic**:
1. Print: `[*] Opening article in browser...`
2. Call `webbrowser.open(article_url)`
3. Call `retry_synopsis_with_selector(article_soup, page_content, article_url)`
4. Store result in variable `generated_synopsis`
5. If `generated_synopsis` is None:
   - Print: `[*] Synopsis generation canceled.`
   - Continue loop (return to edit menu)
6. If `generated_synopsis` is not None:
   - Print: `[+] Synopsis generated successfully`
   - Present sub-menu to user:
     - `[s]et as current synopsis`
     - `[c]ancel and return to edit menu`
   - If user chooses 's':
     - Update `current_synopsis = generated_synopsis`
     - Print: `[+] Synopsis updated`
     - Continue loop (return to edit menu)
   - If user chooses 'c' or anything else:
     - Print: `[*] Synopsis not changed`
     - Continue loop (return to edit menu)

**Design Rationale**:
- Opens browser proactively so user can inspect page while selecting selector
- Offers confirmation before replacing current synopsis
- Stays in edit menu so user can make additional changes if needed
- Consistent with existing edit menu behavior

#### Step 4.4: Update Invalid Choice Handler in Edit Menu

**Location**: Line 638

**Current Code**:
```
else:
    print("[!] Invalid choice. Please enter 1, 2, or b.")
```

**Modification**:
Update error message to include new option:
```
else:
    print("[!] Invalid choice. Please enter 1, 2, 3, or b.")
```

#### Step 4.5: Enhance handle_field_edit() Function for Synopsis Field

**Location**: Lines 331-381 (handle_field_edit function)

**Current Behavior**:
- Function handles both Title and Synopsis editing
- For Synopsis field with CSS selector option (line 350-377):
  - Uses `.get_text(strip=True)` to extract text
  - No Pandoc conversion

**Integration Strategy**:
When field_name is "Synopsis" and user chooses selector method, use Pandoc conversion.

**Modification**:

At line 365 (inside the `elif edit_method == 's'` block), replace text extraction:

**Current Code**:
```
element = article_soup.select_one(selector)
if element:
    new_value = element.get_text(strip=True)
```

**Modified Code**:
1. Before extraction, check if we need raw HTML:
   - For "Synopsis" field: extract HTML and convert via Pandoc
   - For "Title" field: extract text directly (no Pandoc needed)

2. If field_name == "Synopsis":
   - Get raw HTML from article_soup (need to pass this as additional parameter)
   - Call `extract_content_with_selector(raw_html, selector)`
   - If extraction fails, print error and return current_value
   - Call `convert_html_to_markdown(extracted_html)`
   - If conversion fails, print error and return current_value
   - Assign `new_value = markdown_content`
   - Continue with existing success message

3. Else (for Title or other fields):
   - Use existing text extraction logic

**Function Signature Change**:
- Add parameter: `raw_html: Optional[str] = None`
- Only required when editing Synopsis field

**Calling Code Changes**:
- At line 633 (Synopsis edit call): Pass `page_content` as raw_html parameter
- At line 631 (Title edit call): No change needed (raw_html defaults to None)

### Phase 5: Testing and Validation

#### Step 5.1: Unit Testing Strategy

**Test File**: Create new file `test_selector_retry.py` (not required for implementation, but documented for completeness)

**Test Cases to Implement**:

1. **test_normalize_selector_input()**:
   - Unquoted input with spaces: `  #article > div  ` → `#article > div`
   - Double-quoted input: `"#article"` → `#article`
   - Single-quoted input: `'#article'` → `#article`
   - No quotes, no extra spaces: `#article` → `#article`
   - Empty string: `` → ``
   - Whitespace only: `   ` → ``

2. **test_extract_content_with_selector()**:
   - Valid selector matching one element: returns HTML tuple
   - Valid selector matching multiple elements: returns first match
   - Valid selector matching no elements: returns error tuple
   - Invalid selector syntax: returns error tuple
   - Empty HTML input: returns error tuple

3. **test_convert_html_to_markdown()**:
   - Simple HTML paragraph: returns markdown
   - Complex nested HTML: returns markdown
   - Empty HTML string: returns error tuple
   - Malformed HTML: should still return markdown (Pandoc is forgiving)
   - HTML with unicode characters: properly encodes/decodes

4. **test_retry_synopsis_with_selector()** (integration test):
   - Successful flow: selector → HTML → Markdown → LLM → synopsis
   - Selector failure → manual paste → Markdown → LLM → synopsis
   - Selector failure → user cancels: returns None
   - Pandoc failure → manual paste → success
   - LLM failure: returns None

#### Step 5.2: Manual Testing Checklist

**Prerequisites**:
- Install Pandoc on test system
- Configure Gemini API key in .env file
- Have test newsletter issue ready (e.g., issue 764)

**Test Scenario 1: Post-LLM Retry with Valid Selector**:
1. Run script on test newsletter issue
2. Reach a generic article that triggers LLM generation
3. After LLM generates synopsis, choose `[r]etry with selector`
4. Provide valid CSS selector (e.g., copy from Chrome DevTools)
5. Verify: Extraction message displayed
6. Verify: Pandoc conversion message displayed
7. Verify: New synopsis generated
8. Verify: Can retry again with different selector
9. Verify: Can accept/reject after retry

**Test Scenario 2: Post-LLM Retry with Invalid Selector**:
1. Follow steps 1-3 from Scenario 1
2. Provide invalid CSS selector (e.g., `#article{invalid}`)
3. Verify: Validation error displayed
4. Verify: Prompted for manual HTML paste
5. Paste HTML content
6. Verify: Pandoc conversion succeeds
7. Verify: New synopsis generated

**Test Scenario 3: Post-LLM Retry with Selector Matching Nothing**:
1. Follow steps 1-3 from Scenario 1
2. Provide valid but non-matching selector (e.g., `#nonexistent`)
3. Verify: "Selector matched no elements" error displayed
4. Verify: Prompted for manual HTML paste
5. Press Enter to skip
6. Verify: Returns to post-LLM menu

**Test Scenario 4: Initial Scraping Failure with Selector Retry**:
1. Run script on test newsletter issue
2. Reach a generic article where automatic extraction fails
3. Choose `[v]` to view and provide selector
4. Provide valid CSS selector
5. Verify: Content extracted with Pandoc conversion
6. Verify: LLM synopsis generated automatically
7. Verify: Can accept/reject synopsis

**Test Scenario 5: View/Edit Menu - Generate Synopsis**:
1. Run script on test newsletter issue
2. Choose `[v]` to view and edit any article
3. Select option `[3] Generate synopsis with CSS selector`
4. Verify: Browser opens
5. Provide valid CSS selector
6. Verify: Synopsis generated
7. Choose `[s]et` to apply
8. Verify: Synopsis updated
9. Return to accept/reject prompt
10. Verify: New synopsis persisted

**Test Scenario 6: Pandoc Not Installed**:
1. Temporarily rename/move Pandoc binary
2. Run script
3. Verify: Error message displayed with installation instructions
4. Verify: Script exits gracefully

**Test Scenario 7: Chrome DevTools Selector Copy**:
1. Open any article in Chrome
2. Inspect element containing article body
3. Right-click element in DevTools → Copy → Copy selector
4. Follow Scenario 1 steps 1-3
5. Paste selector directly (no manual editing)
6. Verify: Selector works without modification

**Test Scenario 8: Quoted vs Unquoted Selectors**:
1. Test with unquoted selector: `#article > div.content`
2. Test with double-quoted: `"#article > div.content"`
3. Test with single-quoted: `'#article > div.content'`
4. Verify: All three work identically

#### Step 5.3: Edge Case Testing

**Edge Case 1: Empty Pandoc Output**:
- HTML input: `<div></div>` (empty container)
- Verify: Warning displayed
- Verify: Manual paste option offered

**Edge Case 2: Very Large HTML Content**:
- HTML input: Large article with 50+ paragraphs
- Verify: Pandoc completes without timeout
- Verify: LLM accepts large markdown input

**Edge Case 3: HTML with Special Characters**:
- HTML input: Contains unicode, emojis, code snippets
- Verify: Pandoc preserves characters
- Verify: LLM processes correctly

**Edge Case 4: Multiple Rapid Retries**:
- Try 5+ consecutive retries with different selectors
- Verify: No memory leaks or performance degradation
- Verify: Each retry independent of previous

**Edge Case 5: Network Interruption During LLM Call**:
- Trigger selector retry
- Simulate network disconnection during LLM API call
- Verify: Error message displayed
- Verify: Can retry after network restored

### Phase 6: Documentation Updates

#### Step 6.1: Update CLAUDE.md File

**Location**: [CLAUDE.md](../CLAUDE.md)

**Sections to Update**:

1. **Environment Setup section** (after line 8):
   - Add Pandoc installation instructions:
     ```
     3. Install Pandoc (required for HTML to Markdown conversion):
        - macOS: `brew install pandoc`
        - Ubuntu/Debian: `sudo apt-get install pandoc`
        - Other Linux: `sudo yum install pandoc` or download from https://pandoc.org
        - Windows: Download installer from https://pandoc.org/installing.html
     ```

2. **Main Processing Flow section** (lines 13-21):
   - Update step 4 "Interactive Review Loop":
     - Add new `r` option: "Retry LLM synopsis generation with CSS selector"
     - Document selector → Pandoc → LLM flow

3. **AI Synopsis Generation section** (lines 27-31):
   - Add new subsection:
     ```
     - **Selector-based retry**: If initial synopsis unsatisfactory, user can provide CSS selector
     - Extracted HTML is converted to Markdown via Pandoc
     - Markdown content is sent to Gemini for re-generation
     - User can paste HTML manually if selector fails
     ```

4. **Key Implementation Notes section** (end of file):
   - Add bullet: `- **Pandoc integration**: HTML content converted to Markdown before LLM processing for improved synopsis quality`
   - Add bullet: `- **Flexible selector input**: Accepts selectors with or without quotes, compatible with Chrome DevTools copy function`

#### Step 6.2: Create README Section for Pandoc

**Location**: Create or update README.md file

**New Section to Add**:

```markdown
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
```

#### Step 6.3: Add Inline Code Comments

**Key Locations for Comments**:

1. **normalize_selector_input() function**:
   - Comment explaining quote handling logic
   - Example inputs/outputs

2. **convert_html_to_markdown() function**:
   - Comment explaining Pandoc subprocess call
   - Comment on timeout and error handling

3. **extract_content_with_selector() function**:
   - Comment explaining first-match behavior
   - Comment on returning HTML vs text

4. **retry_synopsis_with_selector() function**:
   - Comment explaining workflow stages
   - Comment on fallback logic

5. **Integration points in process_links()**:
   - Comment at line 592: "Add selector-based retry option"
   - Comment at Step 3.2 location: "Enhanced with Pandoc conversion"
   - Comment at line 627: "Add synopsis generation option"

## Implementation Order and Dependencies

### Critical Path

1. **Foundation Layer** (can be implemented in parallel):
   - Step 1.1: Pandoc dependency check
   - Step 1.2: Selector input normalizer
   - Steps 1.3-1.4: HTML extraction and Pandoc conversion

2. **Orchestration Layer** (depends on Foundation Layer):
   - Step 1.5: retry_synopsis_with_selector() function

3. **Integration Layer** (depends on Orchestration Layer):
   - Phase 2: Post-LLM menu integration (highest priority)
   - Phase 3: Initial scraping failure enhancement
   - Phase 4: View/edit workflow enhancement

4. **Validation Layer** (depends on Integration Layer):
   - Phase 5: Testing and validation

5. **Documentation Layer** (can be done in parallel with testing):
   - Phase 6: Documentation updates

### Dependency Graph

```
Pandoc Check (1.1) ──┐
                      │
Normalizer (1.2) ─────┼──► Extractor (1.4) ──┐
                      │                       │
Pandoc Converter (1.3)┴──────────────────────┼──► Orchestrator (1.5) ──┬──► Post-LLM Integration (Phase 2)
                                              │                          │
                                              │                          ├──► Initial Scraping Integration (Phase 3)
                                              │                          │
                                              │                          └──► View/Edit Integration (Phase 4)
                                              │
                                              └──► Testing (Phase 5)
                                                   │
                                                   └──► Documentation (Phase 6)
```

## Data Flow Diagrams

### Selector-Based Retry Flow

```
User selects [r]etry with selector
    ↓
Prompt for CSS selector input
    ↓
Normalize selector (remove quotes, strip whitespace)
    ↓
Validate selector syntax with BeautifulSoup
    ↓
    ├─ Invalid ──► Show error ──► Manual HTML paste fallback
    │
    └─ Valid ──► Extract HTML with selector
                     ↓
                     ├─ No match ──► Show error ──► Manual HTML paste fallback
                     │
                     └─ Match found ──► Convert HTML to Markdown with Pandoc
                                            ↓
                                            ├─ Empty output ──► Warn user ──► Manual HTML paste fallback
                                            │
                                            ├─ Pandoc error ──► Show error ──► Manual HTML paste fallback
                                            │
                                            └─ Success ──► Pass markdown to get_llm_synopsis()
                                                               ↓
                                                               ├─ LLM failure ──► Show error ──► Return to menu
                                                               │
                                                               └─ LLM success ──► Return synopsis
                                                                                      ↓
                                                                                  Display new synopsis
                                                                                      ↓
                                                                                  Show menu with [r]etry option
                                                                                      ↓
                                                                                  User can retry again or accept/reject
```

### Manual HTML Paste Fallback Flow

```
Selector extraction fails OR Pandoc conversion fails
    ↓
Prompt: "Paste HTML content manually (or press Enter to skip):"
    ↓
    ├─ User presses Enter ──► Return None ──► Back to previous menu
    │
    └─ User pastes HTML ──► Convert to Markdown with Pandoc
                                ↓
                                ├─ Conversion fails ──► Show error ──► Return None
                                │
                                └─ Conversion succeeds ──► Pass to get_llm_synopsis()
                                                               ↓
                                                           Return synopsis or None
```

## Variable Naming Conventions

To maintain consistency with existing codebase, use these naming conventions:

- **Function names**: `snake_case` (e.g., `retry_synopsis_with_selector`)
- **Variable names**: `snake_case` (e.g., `markdown_content`, `error_msg`)
- **Constants**: `UPPER_SNAKE_CASE` (none needed for this feature)
- **Function parameters**: `snake_case` with type hints where helpful
- **Return tuples**: Use meaningful names in docstrings (e.g., `(content, error)`)

## Error Message Style Guide

Follow existing error message conventions in the codebase:

- **Info messages**: `[*]` prefix (e.g., `[*] Extracting content with selector...`)
- **Success messages**: `[+]` prefix (e.g., `[+] Content extracted successfully`)
- **Error messages**: `[!]` prefix (e.g., `[!] Error: Selector matched no elements`)
- **User prompts**: No prefix (e.g., `Enter CSS selector:`)

## Performance Considerations

### Optimization Strategies

1. **Response Caching**:
   - The `page_content` variable (line 489) already caches article HTML
   - Reuse this for retry attempts instead of re-fetching
   - No additional network requests needed for retries

2. **Pandoc Subprocess**:
   - Pandoc is fast for typical article sizes (< 1 second)
   - 30-second timeout is generous, prevents hanging
   - No need for async processing

3. **Memory Management**:
   - HTML and Markdown strings are transient
   - Released after function returns
   - No accumulation across retries

4. **LLM API Calls**:
   - Each retry makes one API call
   - Existing `get_llm_synopsis()` function already handles rate limiting
   - No changes needed

### Expected Performance Impact

- **Selector validation**: < 10ms
- **HTML extraction**: < 50ms
- **Pandoc conversion**: 100ms - 1s (depends on HTML size)
- **LLM API call**: 2-5s (existing behavior)
- **Total retry operation**: 2-6s (acceptable for interactive CLI)

## Security Considerations

### Input Validation

1. **CSS Selector Validation**:
   - Already implemented in `validate_css_selector()` (line 193)
   - Checks for dangerous characters: `;`, `{`, `}`
   - Validates with BeautifulSoup parser
   - 500 character length limit

2. **HTML Content Sanitization**:
   - BeautifulSoup provides safe HTML parsing
   - Pandoc runs in isolated subprocess
   - No JavaScript execution risk

3. **Subprocess Safety**:
   - Use `subprocess.run()` with explicit argument list (no shell=True)
   - No user input passed as command arguments
   - User HTML passed via stdin only
   - 30-second timeout prevents DoS

### Risk Assessment

- **Low Risk**: CSS selector injection (mitigated by BeautifulSoup validation)
- **Low Risk**: HTML injection (mitigated by Pandoc subprocess isolation)
- **Low Risk**: Command injection (no shell execution)
- **No Risk**: File system access (Pandoc uses stdin/stdout only)

## Backwards Compatibility

### Breaking Changes

- **None**: All changes are additive

### Behavioral Changes

- **Initial scraping failure**: Now uses Pandoc conversion when selector provided
  - Previous behavior: Direct text extraction with `.get_text()`
  - New behavior: HTML extraction → Pandoc → Markdown → text
  - Impact: Slightly different text format, but improved LLM input quality
  - Mitigation: User can still reject items if synopsis quality degraded

### Migration Path

- **No migration needed**: Script is single-file, no persistent data format changes
- **No version compatibility issues**: JSON output format unchanged

## Rollback Plan

If feature needs to be disabled post-implementation:

1. **Quick Disable** (no code changes):
   - Uninstall Pandoc from system
   - Script will exit with error message on startup
   - Users can reinstall to re-enable

2. **Code Rollback** (selective):
   - Remove `[r]etry with selector` option from line 592 prompt
   - Remove handler for `sub_choice == 'r'` (Phase 2 Step 2.2)
   - Keep new functions but don't call them
   - Revert initial scraping failure changes (Phase 3)
   - Revert view/edit menu changes (Phase 4)

3. **Full Rollback**:
   - Git revert to pre-implementation commit
   - Remove Pandoc from documentation

## Future Enhancement Opportunities

### Short-term (Next Sprint)

1. **Multiline HTML Paste**:
   - Current: Single-line input only
   - Enhancement: Support multiline paste with sentinel terminator
   - Implementation: Use `sys.stdin.read()` until EOF or special marker

2. **Selector History**:
   - Store last 5 successful selectors in memory
   - Offer as quick-select options
   - Implementation: List displayed before prompt

3. **Pandoc Options**:
   - Allow user to specify Pandoc flags
   - Example: `--wrap=none`, `--columns=80`
   - Implementation: Add configuration section at top of file

### Long-term (Future Releases)

1. **Auto-Selector Detection**:
   - Analyze page structure
   - Suggest likely selectors (e.g., `<article>`, `<main>`, `.content`)
   - Implementation: Heuristic function + user confirmation

2. **Selector Testing Mode**:
   - Preview extracted content before sending to LLM
   - Show first 500 characters of Markdown
   - User confirms or tries different selector

3. **Alternative Markdown Converters**:
   - Fallback to html2text Python library if Pandoc not available
   - Less accurate but no system dependency
   - Implementation: Try Pandoc first, fallback on error

## Acceptance Criteria Summary

This implementation satisfies all PRD acceptance criteria:

### US-1: Retry LLM Synopsis After Initial Generation
- ✅ New `[r]etry with selector` option added to post-LLM menu
- ✅ Selector prompt with example shown
- ✅ Accepts quoted and unquoted input
- ✅ Validates syntax before use
- ✅ Handles match failures with manual paste fallback
- ✅ Returns to menu on cancellation

### US-2: HTML to Markdown Conversion
- ✅ Uses Pandoc with `pandoc -f html -t markdown` command
- ✅ Captures stdout as markdown string
- ✅ Warns on empty output with manual paste option
- ✅ Shows clear error if Pandoc not installed
- ✅ Displays Pandoc errors to user

### US-3: LLM Reprocessing with Markdown Content
- ✅ Passes markdown to `get_llm_synopsis()`
- ✅ Shows progress messages during generation
- ✅ Presents new synopsis with same menu options including retry
- ✅ Allows unlimited retries
- ✅ Maintains workflow consistency

### US-4: Apply to Initial Scraping Failure Scenario
- ✅ Enhances existing selector option with Pandoc conversion
- ✅ Follows same selector → validate → extract → Pandoc → LLM workflow
- ✅ Falls back to manual paste on failure
- ✅ Generates LLM synopsis automatically after extraction

### US-5: Apply to View/Edit Workflow
- ✅ Adds new menu option for CSS selector generation
- ✅ Integrates with existing edit capabilities
- ✅ User can return to menu after generation
- ✅ Seamless workflow integration

### US-6: CSS Selector Input Handling
- ✅ Accepts all quoted and unquoted formats
- ✅ Strips whitespace
- ✅ Treats entire line as single selector
- ✅ Compatible with Chrome DevTools copy function

### US-7: CSS Selector Validation
- ✅ Validates with BeautifulSoup parser
- ✅ Shows error with details
- ✅ Re-prompts after validation failure
- ✅ Catches syntax errors before extraction attempt

## Questions and Clarifications

### Resolved Assumptions

1. **Assumption**: The `page_content` variable (raw HTML) is available in scope for retry attempts
   - **Validation**: Confirmed at line 489 in `process_links()` function

2. **Assumption**: `get_llm_synopsis()` accepts any text content, not just HTML
   - **Validation**: Confirmed at line 305, function accepts generic `article_text` parameter

3. **Assumption**: BeautifulSoup's CSS selector support matches Chrome DevTools selector format
   - **Validation**: BeautifulSoup uses `soupsieve` library which supports CSS3+ selectors

4. **Assumption**: Pandoc is suitable for article HTML to Markdown conversion
   - **Validation**: Pandoc is industry standard, handles edge cases well

### Open Questions for Stakeholder

None - all requirements clarified through PRD Q&A.

## Implementation Checklist

Use this checklist during implementation:

### Phase 1: Core Infrastructure
- [ ] Add `subprocess` and `shlex` imports
- [ ] Implement `check_pandoc_installed()` function
- [ ] Add Pandoc check call in `__main__` section
- [ ] Implement `normalize_selector_input()` function
- [ ] Implement `convert_html_to_markdown()` function
- [ ] Implement `extract_content_with_selector()` function
- [ ] Implement `retry_synopsis_with_selector()` function
- [ ] Test all functions with print statements

### Phase 2: Post-LLM Integration
- [ ] Update menu prompt at line 592
- [ ] Add `elif sub_choice == 'r'` handler
- [ ] Test retry loop with valid selector
- [ ] Test retry loop with invalid selector
- [ ] Test retry loop with manual paste fallback
- [ ] Test multiple consecutive retries
- [ ] Update invalid choice error message

### Phase 3: Initial Scraping Integration
- [ ] Modify selector extraction at lines 556-570
- [ ] Add Pandoc conversion to extracted HTML
- [ ] Add manual paste fallback
- [ ] Test with failed extraction scenarios
- [ ] Verify LLM generation after successful extraction

### Phase 4: View/Edit Integration
- [ ] Add menu option 3 to edit menu display
- [ ] Add handler for edit_choice == '3'
- [ ] Add browser open and selector retry call
- [ ] Add synopsis confirmation sub-menu
- [ ] Update invalid choice error message
- [ ] Modify `handle_field_edit()` function signature
- [ ] Add Pandoc conversion to Synopsis field editing
- [ ] Update function calls with new parameter

### Phase 5: Testing
- [ ] Run manual test scenarios 1-8
- [ ] Test edge cases
- [ ] Verify error handling
- [ ] Test with real newsletter data
- [ ] Performance testing with large HTML

### Phase 6: Documentation
- [ ] Update CLAUDE.md Environment Setup section
- [ ] Update CLAUDE.md Main Processing Flow section
- [ ] Update CLAUDE.md Implementation Notes section
- [ ] Create/update README.md with Pandoc instructions
- [ ] Add inline code comments
- [ ] Review all documentation for accuracy

### Final Verification
- [ ] All acceptance criteria met
- [ ] No breaking changes introduced
- [ ] Error messages consistent with style guide
- [ ] Code follows naming conventions
- [ ] Performance impact acceptable
- [ ] Security considerations addressed
- [ ] Ready for code review

---

**Document Version**: 1.0
**Last Updated**: 2025-10-10
**Author**: Software Architect
**Status**: Ready for Implementation
