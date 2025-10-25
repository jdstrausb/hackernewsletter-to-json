# Incremental Progress Saving - Product Requirements Document

## Overview

The `hackernewsletter_to_json.py` script currently processes newsletter items interactively but does not save progress incrementally. If the script crashes or encounters an error during processing, all work is lost and the user must restart from the beginning. This PRD defines a feature to save progress incrementally and enable resume functionality.

## Problem Statement

When processing Hacker Newsletter issues, users may spend significant time reviewing, editing, and accepting/rejecting items (often 20+ items per newsletter). If the script crashes due to errors (e.g., invalid CSS selector input, network issues, or unexpected HTML structure), all progress is lost. This creates a poor user experience and wastes valuable time.

### Current Pain Points

1. No incremental save mechanism - progress exists only in memory
2. Script crashes result in complete loss of work
3. Long processing sessions are high-risk (one error = start over)
4. No way to pause and resume work on a newsletter issue

## Goals

1. Enable automatic incremental progress saving after each item decision (accept/reject)
2. Allow users to resume processing from the last saved state after a crash or interruption
3. Maintain backward compatibility with existing JSON output format
4. Improve error handling to prevent crashes from invalid user input

## Non-Goals

1. Supporting multiple concurrent processing sessions for different issues
2. Cloud-based or distributed state management
3. Undo/redo functionality for already processed items
4. Manual checkpoint creation by users

## User Stories

### Story 1: Incremental Progress Saving
**As a** newsletter processor
**I want** the script to automatically save my progress after each item decision
**So that** my work is preserved if the script crashes or I need to stop

**Acceptance Criteria:**
- [ ] Script creates a temporary JSON file (`.tmp.json` extension) when processing begins
- [ ] File is saved after each accepted item with `"state": "accepted"`
- [ ] File is saved after each rejected item with `"state": "rejected"`
- [ ] Current item being processed has `"state": "pending"`
- [ ] Temporary file follows naming pattern: `hacker_newsletter_<issue>_<date>.tmp.json`
- [ ] Save operation does not noticeably slow down the interactive workflow

### Story 2: Automatic Resume Detection
**As a** newsletter processor
**I want** the script to automatically detect and resume from an in-progress file
**So that** I don't lose work when I restart the script

**Acceptance Criteria:**
- [ ] Script checks for existing `.tmp.json` file for the given issue number on startup
- [ ] If found, script displays summary: "Found in-progress file: X accepted, Y rejected, Z remaining"
- [ ] Script automatically resumes from the first item with `"state": "pending"`
- [ ] Accepted and rejected items are skipped (not re-presented to user)
- [ ] If no in-progress file exists, script proceeds normally with new file creation

### Story 3: Successful Completion Cleanup
**As a** newsletter processor
**I want** the temporary file to be cleaned up when I finish processing
**So that** the final output matches the expected format

**Acceptance Criteria:**
- [ ] When all items are processed, script removes `"state"` property from all objects
- [ ] Temporary file is renamed to final format: `hacker_newsletter_<issue>_<date>.json`
- [ ] Final JSON output is identical to current format (no state metadata)
- [ ] Success message indicates: "Processing complete. X items saved to [filename]"

### Story 4: Graceful Exit Preservation
**As a** newsletter processor
**I want** my progress saved if I cancel or quit mid-session
**So that** I can resume later without losing work

**Acceptance Criteria:**
- [ ] Ctrl+C or keyboard interrupt saves current state before exiting
- [ ] Script displays message: "Progress saved. Run script again to resume."
- [ ] `.tmp.json` file contains all accepted/rejected items up to interruption point
- [ ] Last item being worked on is saved with `"state": "pending"`

### Story 5: CSS Selector Error Recovery
**As a** newsletter processor
**I want** the script to handle invalid CSS selector input gracefully
**So that** invalid selectors don't crash the script and lose my progress

**Acceptance Criteria:**
- [ ] Script validates CSS selector syntax before attempting to use it
- [ ] Invalid selectors trigger error message: "Invalid CSS selector syntax. Please try again."
- [ ] Script catches exceptions from `select_one()` and allows retry
- [ ] User returns to selection menu (y/n/v/g) after CSS selector error
- [ ] No data loss occurs from CSS selector errors
- [ ] Progress is still saved to `.tmp.json` even if errors occur

## Technical Specifications

### State Management

**Item State Values:**
- `"accepted"` - Item reviewed and accepted by user
- `"rejected"` - Item reviewed and rejected by user
- `"pending"` - Item currently being processed (only one item should have this state)

**Temporary File Format:**
```json
[
  {
    "id": "01",
    "title": "Example Article",
    "body": "Article synopsis...",
    "source": "https://example.com",
    "tag": "hackernewsletter-favorites",
    "state": "accepted"
  },
  {
    "id": "02",
    "title": "Another Article",
    "body": "Article synopsis...",
    "source": "https://example.com",
    "tag": "hackernewsletter-deep-dives",
    "state": "rejected"
  },
  {
    "id": "03",
    "title": "Current Article",
    "body": "Article synopsis...",
    "source": "https://example.com",
    "tag": "hackernewsletter-favorites",
    "state": "pending"
  }
]
```

### Resume Logic

1. On script startup, check for `hacker_newsletter_<issue>_<date>.tmp.json`
2. If found:
   - Load JSON and count states
   - Display summary to user
   - Find item with `"state": "pending"`
   - Resume processing from that item's index in the original newsletter
3. If not found:
   - Create new `.tmp.json` file
   - Begin normal processing

### Save Operations

**When to save:**
- After user accepts item (`user_input == 'y'`)
- After user rejects item (`user_input == 'n'`)
- On graceful exit (Ctrl+C handler)
- Before processing each new item (mark as "pending")

**Save function pseudocode:**
```python
def save_progress(filename, accepted_items):
    with open(filename, 'w') as f:
        json.dump(accepted_items, f, indent=2)
```

### Error Handling Enhancements

**CSS Selector Validation:**
```python
def validate_css_selector(selector):
    """Basic CSS selector syntax validation"""
    try:
        # Attempt to parse selector (implementation needed)
        # Return True if valid, False otherwise
        return True
    except:
        return False
```

**Exception Wrapping:**
```python
try:
    container = article_soup.select_one(user_selector)
except Exception as e:
    print(f"[!] Error with selector: {e}")
    print("[*] Please try again or return to main menu.")
    continue
```

## Implementation Considerations

### File I/O Performance
- JSON writes are incremental and small (typically <100 items)
- Performance impact should be negligible (<100ms per save)
- No special optimization required for this use case

### Edge Cases

1. **Corrupted `.tmp.json` file**: Script should detect and prompt user to start fresh or attempt recovery
2. **Multiple `.tmp.json` files**: Should not occur (single issue number = single temp file)
3. **Manual edits to `.tmp.json`**: Not officially supported but script should handle gracefully
4. **Newsletter structure changes**: Resume should work as long as item count matches

### Backward Compatibility

- Existing JSON output format remains unchanged
- Old scripts/tools consuming JSON output are unaffected
- `.tmp.json` files are internal implementation detail

## Success Metrics

1. **Crash Recovery Rate**: 100% of crashes preserve progress up to last saved item
2. **Resume Success Rate**: 95%+ of resume attempts successfully continue processing
3. **Data Loss Events**: Zero data loss events due to crashes or errors
4. **User Feedback**: Positive feedback on reduced frustration and time savings

## Future Enhancements (Out of Scope)

- Review/edit previously accepted items during resume
- Progress bar showing completion percentage
- Batch undo/redo for recent decisions
- Export/import of `.tmp.json` files for sharing processing state
- Support for multiple concurrent issue processing
