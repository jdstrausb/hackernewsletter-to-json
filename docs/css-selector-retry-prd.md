# CSS Selector-Based LLM Synopsis Retry - Product Requirements Document

## Overview

This PRD defines enhancements to the hackernewsletter_to_json.py script to improve LLM-generated synopsis quality through user-directed content extraction. When the LLM generates an unsatisfactory synopsis, users will be able to specify CSS selectors to precisely target article content, which is then converted to markdown and reprocessed by the LLM.

## Problem Statement

Currently, when the LLM generates a synopsis that doesn't meet user expectations, the available options are limited:
- Accept the flawed synopsis
- Reject the entire item
- View/edit manually
- No option to retry LLM generation with better-targeted content

This limitation occurs at multiple points in the workflow where content extraction may fail or produce suboptimal results. Users need a way to guide the script to extract the correct content and retry LLM synopsis generation.

## Goals

1. **Primary Goal**: Enable users to retry LLM synopsis generation using CSS selector-targeted content extraction
2. **Secondary Goal**: Standardize this retry mechanism across all synopsis generation points in the script
3. **Tertiary Goal**: Improve content extraction quality through HTML-to-Markdown conversion via Pandoc

## Non-Goals

- Automatic CSS selector detection or recommendation
- Content length validation or filtering
- Replacing existing manual paste workflows
- Multi-selector batch processing

## User Stories

### US-1: Retry LLM Synopsis After Initial Generation
**As a** newsletter curator
**I want to** provide a CSS selector to retry LLM synopsis generation
**So that** I can get a better synopsis based on more precisely targeted article content

**Acceptance Criteria**:
- [ ] After LLM generates a synopsis, user sees new option: `[r]etry with selector`
- [ ] When user selects `r`, they are prompted: "Enter CSS selector (e.g., #article_body > div.container):"
- [ ] Script accepts selector input with or without quotation marks
- [ ] If selector has no quotes, script treats entire input as single string selector value
- [ ] If selector has quotes, script uses the quoted string value directly
- [ ] Script validates CSS selector syntax before attempting to use it
- [ ] If validation fails, user sees error message and is re-prompted for selector
- [ ] Script fetches the article's response body HTML again (or uses cached response)
- [ ] Script attempts to extract element matching the selector (including all child nodes)
- [ ] If selector matches multiple elements, script uses the first match
- [ ] If selector matches no elements, script shows error: "Selector matched no elements"
- [ ] After selector failure, user is prompted: "Paste HTML content manually (or press Enter to skip):"
- [ ] If user pastes HTML, script proceeds to Pandoc conversion
- [ ] If user presses Enter, script returns to previous menu options

### US-2: HTML to Markdown Conversion
**As a** newsletter curator
**I want** extracted HTML content converted to clean Markdown
**So that** the LLM receives well-structured content for synopsis generation

**Acceptance Criteria**:
- [ ] Script uses Pandoc to convert HTML to Markdown
- [ ] Conversion command: `pandoc -f html -t markdown`
- [ ] Script captures Pandoc stdout as markdown string
- [ ] If Pandoc returns empty output, script warns: "Warning: Pandoc returned empty content"
- [ ] After empty output warning, user is prompted to paste HTML manually
- [ ] If Pandoc returns non-empty output (even if short), script proceeds without warning
- [ ] If Pandoc is not installed, script shows clear error: "Error: Pandoc is required but not installed. Install via: [installation command]"
- [ ] Pandoc errors are captured and displayed to user

### US-3: LLM Reprocessing with Markdown Content
**As a** newsletter curator
**I want** the markdown content sent to the LLM for synopsis generation
**So that** I receive a new synopsis based on the correctly extracted content

**Acceptance Criteria**:
- [ ] After successful Pandoc conversion, script passes markdown string to `get_llm_synopsis()`
- [ ] User sees message: "Fetching LLM synopsis from selector-based content..."
- [ ] LLM generates new synopsis using the markdown-formatted content
- [ ] User is shown the new synopsis with same options as original: `[s]et, [y]es, [n]o, [v]iew/edit, [r]etry with selector`
- [ ] User can retry with a different selector (no retry limit)
- [ ] Each retry follows the same workflow: selector → HTML extraction → Pandoc → LLM
- [ ] User's choice persists through retry loop until final decision (y/n)

### US-4: Apply to Initial Scraping Failure Scenario
**As a** newsletter curator
**I want** the CSS selector retry option available when initial scraping fails
**So that** I can recover from extraction failures without rejecting the item

**Acceptance Criteria**:
- [ ] When `extract_main_body_text()` fails or returns insufficient content
- [ ] User sees option to provide CSS selector before manual paste prompt
- [ ] Workflow follows same pattern: selector → validate → extract → Pandoc → LLM
- [ ] If selector-based extraction succeeds, LLM synopsis is generated
- [ ] User reviews synopsis with standard options including additional retry
- [ ] If selector-based extraction fails, user falls back to manual paste

### US-5: Apply to View/Edit Workflow
**As a** newsletter curator
**I want** the CSS selector retry option in the view/edit (`v`) workflow
**So that** I can use targeted extraction when manually reviewing articles

**Acceptance Criteria**:
- [ ] When user selects `v` (view/edit), they see additional option: `[c]SS selector`
- [ ] Selecting `c` triggers the selector-based extraction workflow
- [ ] After LLM generates synopsis from selector content, user can accept or continue editing
- [ ] User can return to view/edit menu to try different selector
- [ ] Workflow integrates seamlessly with existing view/edit options

### US-6: CSS Selector Input Handling
**As a** newsletter curator
**I want** to copy CSS selectors directly from Chrome DevTools inspector
**So that** I can use selectors without manual formatting

**Acceptance Criteria**:
- [ ] Script accepts unquoted selector input: `#article > div.content`
- [ ] Script accepts quoted selector input: `"#article > div.content"`
- [ ] Script accepts single-quoted selector input: `'#article > div.content'`
- [ ] Script strips leading/trailing whitespace from input
- [ ] Script treats entire input line as single selector (no splitting on spaces within selector)
- [ ] Example valid inputs:
  - `#article_body > div.article_body_container`
  - `"main article.post-content"`
  - `'div[class*="article"] > p'`
  - `.post-content`
  - `article > div:first-child`

### US-7: CSS Selector Validation
**As a** newsletter curator
**I want** immediate feedback if my CSS selector is invalid
**So that** I can correct syntax errors before extraction attempts

**Acceptance Criteria**:
- [ ] Script validates selector using BeautifulSoup's CSS selector parser
- [ ] Invalid selector syntax triggers error: "Invalid CSS selector syntax: [error details]"
- [ ] User is re-prompted for valid selector after syntax error
- [ ] Valid selector proceeds to extraction attempt
- [ ] Validation catches common errors:
  - Unclosed brackets
  - Invalid pseudo-selectors
  - Malformed attribute selectors
  - Empty selector strings

## Technical Requirements

### Dependencies
- **Pandoc**: Add as required system dependency
  - Document installation instructions in README
  - Add dependency check on script startup
  - Provide helpful error message if missing

### New Functions

#### `extract_content_with_selector(html_content: str, css_selector: str) -> Optional[str]`
- Accepts HTML content and CSS selector
- Validates selector syntax
- Extracts matching element(s) with child nodes
- Returns HTML string of extracted content or None if no match
- Raises exception for invalid selector syntax

#### `convert_html_to_markdown(html_content: str) -> Optional[str]`
- Accepts HTML string
- Calls Pandoc subprocess: `pandoc -f html -t markdown`
- Returns markdown string or None if conversion fails
- Handles Pandoc errors gracefully

#### `retry_llm_with_selector(response_html: str, article_url: str) -> Optional[str]`
- Orchestrates the selector-based retry workflow
- Prompts user for CSS selector
- Calls `extract_content_with_selector()`
- Calls `convert_html_to_markdown()`
- Calls `get_llm_synopsis()` with markdown content
- Returns new synopsis or None if user cancels

### Modified Functions

#### `process_links()`
- Add `[r]etry with selector` option to post-LLM-generation menu
- Integrate `retry_llm_with_selector()` into control flow
- Maintain cached response HTML for retry attempts
- Update prompts to include new option

#### `get_llm_synopsis()`
- Ensure function accepts markdown-formatted content
- No changes needed if already content-agnostic

### Error Handling

| Error Scenario | User Experience |
|---------------|-----------------|
| Invalid CSS selector syntax | Show error, re-prompt for selector |
| Selector matches no elements | Show error, offer manual HTML paste |
| Pandoc not installed | Show installation instructions, exit gracefully |
| Pandoc conversion fails | Show error, offer manual HTML paste |
| Pandoc returns empty content | Warn user, offer manual HTML paste |
| LLM API failure | Show error, return to previous menu |
| Network timeout on re-fetch | Show error, allow retry or skip |

## User Interface Changes

### Current Post-LLM Menu
```
--- LLM Generated Synopsis ---
[synopsis text]
----------------------------
Action? ([s]et, [y]es, [n]o, [v]iew/edit):
```

### New Post-LLM Menu
```
--- LLM Generated Synopsis ---
[synopsis text]
----------------------------
Action? ([s]et, [y]es, [n]o, [v]iew/edit, [r]etry with selector):
```

### Selector Input Flow
```
Enter CSS selector (e.g., #article > div.content):
> #main-article > div.body

[*] Extracting content with selector...
[+] Content extracted successfully
[*] Converting HTML to Markdown...
[+] Markdown conversion complete
[*] Fetching LLM synopsis from selector-based content...

--- LLM Generated Synopsis ---
[new synopsis text]
----------------------------
Action? ([s]et, [y]es, [n]o, [v]iew/edit, [r]etry with selector):
```

### Selector Failure Flow
```
Enter CSS selector (e.g., #article > div.content):
> #nonexistent-element

[!] Error: Selector matched no elements
[*] Please paste HTML content manually (or press Enter to skip):
> [user pastes HTML or presses Enter]
```

## Testing Requirements

### Unit Tests
- [ ] CSS selector parsing with various quote styles
- [ ] CSS selector validation (valid and invalid cases)
- [ ] HTML extraction with valid selector
- [ ] HTML extraction with invalid selector
- [ ] Pandoc conversion with valid HTML
- [ ] Pandoc conversion with malformed HTML
- [ ] Pandoc empty output handling

### Integration Tests
- [ ] End-to-end selector retry workflow
- [ ] Fallback to manual paste after selector failure
- [ ] Multiple retry attempts in succession
- [ ] Integration with existing LLM synopsis generation
- [ ] Integration with view/edit workflow
- [ ] Integration with initial scraping failure scenario

### Manual Testing Scenarios
- [ ] Copy selector from Chrome DevTools, paste into script
- [ ] Test with complex nested selectors
- [ ] Test with attribute selectors
- [ ] Test with pseudo-selectors (if supported by BeautifulSoup)
- [ ] Test with selector that matches multiple elements
- [ ] Test with empty/whitespace-only selector input
- [ ] Test Pandoc conversion with various article structures
- [ ] Verify LLM receives clean markdown content

## Success Metrics

- **User Acceptance Rate**: % of items accepted after selector-based retry (target: >70%)
- **Retry Usage Rate**: % of LLM-generated synopses where user invokes retry (baseline to be established)
- **Selector Success Rate**: % of user-provided selectors that successfully extract content (target: >80%)
- **Manual Paste Fallback Rate**: % of selector failures that result in manual paste (track for UX improvement)

## Implementation Phases

### Phase 1: Core Infrastructure (Priority: High)
- Implement `extract_content_with_selector()`
- Implement `convert_html_to_markdown()`
- Add Pandoc dependency check
- Add CSS selector validation
- Unit tests for new functions

### Phase 2: Post-LLM Retry Integration (Priority: High)
- Add `[r]etry with selector` option to post-LLM menu
- Implement retry loop with selector input
- Integrate Pandoc conversion and LLM reprocessing
- Handle all error scenarios with user prompts
- Integration tests for complete flow

### Phase 3: Initial Scraping Failure Integration (Priority: Medium)
- Add selector option to initial scraping failure scenario
- Ensure consistent UX with post-LLM retry flow
- Test integration with existing fallback mechanisms

### Phase 4: View/Edit Workflow Integration (Priority: Medium)
- Add CSS selector option to view/edit menu
- Integrate with existing manual edit capabilities
- Test seamless transition between options

### Phase 5: Documentation & Polish (Priority: Low)
- Update README with Pandoc installation instructions
- Document CSS selector best practices
- Add example selectors for common article structures
- User guide for Chrome DevTools selector copying

## Dependencies

### External Dependencies
- **Pandoc**: Required system dependency (add to requirements documentation)
- **BeautifulSoup4**: Already in requirements.txt (used for CSS selector validation and extraction)

### Python Packages
- `subprocess`: Standard library (for Pandoc calls)
- `shlex`: Standard library (for safe command construction)

## Open Questions

None - all clarifications received from stakeholder.

## Revision History

| Version | Date | Author | Changes |
|---------|------|--------|---------|
| 1.0 | 2025-10-10 | Product Manager | Initial PRD based on stakeholder requirements |

