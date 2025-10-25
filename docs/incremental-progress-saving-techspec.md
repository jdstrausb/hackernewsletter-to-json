# Incremental Progress Saving - Technical Specification

## Overview

This document provides a detailed technical design and step-by-step implementation guide for adding incremental progress saving and resume functionality to the `hackernewsletter_to_json.py` script. The feature will save work-in-progress to a temporary JSON file after each item decision, enabling recovery from crashes and session interruptions.

## Architecture Overview

### Current Flow
1. User runs script with issue number
2. Script fetches newsletter HTML and parses issue details
3. `process_links()` iterates through all newsletter items
4. User interacts with each item (accept/reject/edit)
5. All accepted items stored in memory (`accepted_items` list)
6. Final JSON written only at successful completion

### New Flow with Progress Saving
1. User runs script with issue number
2. **[NEW]** Script checks for existing `.tmp.json` file for this issue
3. **[NEW]** If found: Load existing progress, display summary, identify resume point
4. **[NEW]** If not found: Create new temporary file
5. Script fetches newsletter HTML and parses issue details
6. `process_links()` iterates through items
7. **[NEW]** For each item, mark as "pending" and save before processing
8. User interacts with item (accept/reject/edit)
9. **[NEW]** After decision, update state ("accepted"/"rejected") and save
10. **[NEW]** On completion: Strip state properties and rename temp file to final
11. **[NEW]** On interruption: Save current state and exit gracefully

## Integration Points

### Key Functions to Modify

1. **`__main__` block (lines 379-407)**: Add resume detection and initialization logic
2. **`process_links()` (lines 160-377)**: Add progress saving after each decision
3. **CSS selector handling (lines 254-258)**: Add error handling and validation
4. **Item acceptance logic (lines 345-371)**: Add state tracking and save calls
5. **Item rejection logic (lines 372-373)**: Add state tracking and save calls

### New Functions to Create

1. **`build_temp_filename(issue_number, issue_date)`**: Construct temp filename
2. **`build_final_filename(issue_number, issue_date)`**: Construct final filename
3. **`check_for_resume_file(temp_filename)`**: Check if temp file exists
4. **`load_progress(temp_filename)`**: Load and validate existing progress
5. **`display_resume_summary(items)`**: Show progress summary to user
6. **`find_resume_point(items)`**: Locate item with "pending" state
7. **`save_progress(temp_filename, items)`**: Write items to temp file
8. **`mark_item_pending(items, new_item)`**: Add/update item with pending state
9. **`update_item_state(items, item_id, state)`**: Update existing item state
10. **`finalize_output(temp_filename, final_filename)`**: Strip states and rename
11. **`validate_css_selector(selector)`**: Validate CSS selector syntax
12. **`setup_signal_handler(temp_filename, items)`**: Handle Ctrl+C gracefully
13. **`build_newsletter_links_list(soup)`**: Extract all processable links upfront

## Data Structures

### Temporary File Format
Each item object includes a `state` property:
- `"pending"`: Currently being processed (only one item can have this state)
- `"accepted"`: User accepted this item
- `"rejected"`: User rejected this item

### State Tracking Variables
The `process_links()` function needs to track:
- `temp_filename`: Path to temporary JSON file
- `all_items`: Combined list of accepted/rejected/pending items
- `resume_mode`: Boolean indicating if resuming from existing progress
- `resume_index`: Index in newsletter links to resume from

## Step-by-Step Implementation Guide

### Step 1: Add Signal Handler Setup

**Location**: After imports, before main function definitions

**Action**: Import the `signal` module to handle Ctrl+C interrupts.

**Details**:
- Add `import signal` to the imports section at the top of the file
- This enables graceful shutdown handling

### Step 2: Create Filename Builder Functions

**Location**: After `get_issue_details()` function (around line 64)

**Function 1: `build_temp_filename(issue_number, issue_date)`**
- Takes issue number and date as parameters
- Returns string in format: `hacker_newsletter_{issue_number}_{issue_date}.tmp.json`
- Use f-string formatting

**Function 2: `build_final_filename(issue_number, issue_date)`**
- Takes issue number and date as parameters
- Returns string in format: `hacker_newsletter_{issue_number}_{issue_date}.json`
- Use f-string formatting

### Step 3: Create Resume Detection Functions

**Location**: After filename builder functions

**Function 1: `check_for_resume_file(temp_filename)`**
- Takes temp filename as parameter
- Uses `os.path.exists()` to check if file exists
- Returns boolean (True if exists, False otherwise)

**Function 2: `load_progress(temp_filename)`**
- Takes temp filename as parameter
- Opens file and uses `json.load()` to read contents
- Wraps in try-except to catch JSON decode errors or file issues
- On error: Print error message, return None
- On success: Return list of item dictionaries

**Function 3: `display_resume_summary(items)`**
- Takes list of items as parameter
- Counts items by state: accepted, rejected, pending
- Calculates remaining (pending + not yet processed)
- Prints formatted message: "Found in-progress file: X accepted, Y rejected, Z remaining"

**Function 4: `find_resume_point(items)`**
- Takes list of items as parameter
- Iterates through items to find one with `"state": "pending"`
- Returns the item dictionary if found, None otherwise
- If multiple pending items exist, return the first one found

### Step 4: Create Progress Save Function

**Location**: After resume detection functions

**Function: `save_progress(temp_filename, items)`**
- Takes temp filename and list of items as parameters
- Opens temp file in write mode
- Uses `json.dump()` with `indent=2` for pretty formatting
- Wraps in try-except to handle write errors
- On error: Print error message but don't crash
- This function should be called frequently so must be fast and reliable

### Step 5: Create State Management Functions

**Location**: After `save_progress()` function

**Function 1: `mark_item_pending(items, new_item)`**
- Takes current items list and new item dict as parameters
- Adds `"state": "pending"` to new_item dictionary
- Appends new_item to items list
- Returns updated items list

**Function 2: `update_item_state(items, item_id, state)`**
- Takes items list, item ID string, and new state as parameters
- Finds item in list by matching `"id"` field
- Updates the item's `"state"` field to new value
- Returns updated items list
- State values: "accepted", "rejected", or "pending"

**Function 3: `find_item_by_id(items, item_id)`**
- Takes items list and item ID string as parameters
- Iterates through items to find matching ID
- Returns item dictionary if found, None otherwise

### Step 6: Create Finalization Function

**Location**: After state management functions

**Function: `finalize_output(temp_filename, final_filename, items)`**
- Takes temp filename, final filename, and items list as parameters
- Creates new list by iterating through items
- For each item: Create copy of dict without "state" key using dict comprehension or pop()
- Writes cleaned items to final filename using `json.dump()` with `indent=2`
- Deletes temp file using `os.remove()`
- Returns count of accepted items (items that had `"state": "accepted"`)

### Step 7: Create CSS Selector Validation Function

**Location**: After finalization function

**Function: `validate_css_selector(selector)`**
- Takes selector string as parameter
- Basic validation checks:
  - Not empty or whitespace-only
  - Does not contain dangerous characters (`;`, `{`, `}` which might indicate injection)
  - Has reasonable length (< 500 characters)
- Advanced validation (optional): Use BeautifulSoup to test selector on empty soup
- Returns tuple: (is_valid: bool, error_message: str or None)

### Step 8: Create Signal Handler Function

**Location**: After validation function

**Function: `setup_signal_handler(temp_filename, items_container)`**
- Takes temp filename and mutable items container (list wrapper or dict) as parameters
- Defines inner function `signal_handler(signum, frame)` that:
  - Prints newline and message: "\n[!] Interrupt received. Saving progress..."
  - Calls `save_progress(temp_filename, items_container['items'])`
  - Prints: "Progress saved. Run script again to resume."
  - Calls `sys.exit(0)` to exit cleanly
- Registers handler with: `signal.signal(signal.SIGINT, signal_handler)`

### Step 9: Create Newsletter Links Extractor

**Location**: After signal handler function

**Function: `build_newsletter_links_list(soup)`**
- Takes BeautifulSoup object as parameter
- Extracts content cell using: `soup.select_one("#content tr:nth-child(3) td")`
- Finds all h2 section headers
- Iterates through sections and their siblings
- For each valid link paragraph:
  - Skip if section is "sponsor" or "classifieds"
  - Skip if paragraph contains "sponsored" span
  - Extract link element, title text, article URL, section name
  - Create dict: `{"section": section_name, "url": article_url, "title_text": title_text, "sibling": sibling}`
- Returns list of link dictionaries in processing order
- This enables knowing total count and matching resume items to newsletter links

### Step 10: Modify Main Block for Resume Detection

**Location**: `__main__` block (lines 379-407)

**Changes**:
1. After extracting issue_number and issue_date (line 395):
   - Call `build_temp_filename()` to get temp filename
   - Call `build_final_filename()` to get final filename
   - Store both in variables

2. Before calling `process_links()` (before line 399):
   - Call `check_for_resume_file(temp_filename)`
   - If True:
     - Call `load_progress(temp_filename)` to get existing items
     - If load successful:
       - Call `display_resume_summary(items)` to show progress
       - Call `find_resume_point(items)` to get pending item
       - Set `resume_mode = True` and store resume data
     - If load fails:
       - Print error, ask user if they want to start fresh
       - If yes: delete temp file and proceed normally
       - If no: exit script
   - If False:
     - Set `resume_mode = False`
     - Initialize empty items list

3. Call `build_newsletter_links_list(soup)` to get all links before processing

4. Pass additional parameters to `process_links()`:
   - `temp_filename`
   - `existing_items` (if resuming) or `[]` (if new)
   - `resume_mode` boolean
   - `newsletter_links` list
   - `issue_number` and `issue_date` for item ID generation

5. After `process_links()` returns (line 399):
   - Change from writing to final file directly
   - Instead call `finalize_output(temp_filename, final_filename, returned_items)`
   - Print success message with count of accepted items

### Step 11: Modify process_links() Function Signature

**Location**: Line 160

**Changes**:
- Update function signature to accept new parameters:
  - `process_links(soup, temp_filename, existing_items, resume_mode, newsletter_links, issue_number, issue_date)`
- Add docstring explaining new parameters

### Step 12: Modify process_links() Initialization

**Location**: Lines 164-175

**Changes**:
1. Replace current link extraction with use of pre-built `newsletter_links` parameter
2. Initialize `all_items` variable:
   - If `resume_mode` is True: Use `existing_items` as starting point
   - If False: Start with empty list
3. Determine starting `item_id`:
   - If resuming: Find highest ID in existing_items and add 1
   - If new: Start at 1
4. Create items container for signal handler: `items_container = {'items': all_items}`
5. Call `setup_signal_handler(temp_filename, items_container)`

### Step 13: Add Resume Skip Logic

**Location**: Beginning of main processing loop (after line 184)

**Changes**:
1. Before processing each link from `newsletter_links`:
   - Check if item already exists in `all_items` by matching source URL
   - Match by cleaning URL same way (remove query params, trailing slash)
   - If found and state is "accepted" or "rejected":
     - Print: "[*] Skipping already processed item: {title[:50]}..."
     - Continue to next link
   - If found and state is "pending":
     - Print: "[*] Resuming from: {title[:50]}..."
     - Proceed with processing this item
     - After processing, update its state instead of adding new item

### Step 14: Add Pre-Processing Save

**Location**: Before fetching article content (before line 196)

**Changes**:
1. Before `requests.get(article_url)`:
   - Create preliminary item dict with available data:
     - Generate item_id
     - Use title_text from newsletter
     - Set body to empty string temporarily
     - Set source URL
     - Set tag from section name
     - Add `"state": "pending"`
   - Check if this is a resume item update or new item:
     - If updating: Call `update_item_state(all_items, item_id, "pending")`
     - If new: Call `mark_item_pending(all_items, preliminary_item)`
   - Call `save_progress(temp_filename, all_items)`
   - Update items_container: `items_container['items'] = all_items`

### Step 15: Modify Item Acceptance Logic

**Location**: Lines 345-371 (when `user_input == 'y'`)

**Changes**:
1. After building item dict (line 360-368):
   - Add `"state": "accepted"` to item dictionary
   - Find and update item in `all_items` by item_id:
     - Update title, body, source, tag, HN_comments (if exists), and state
   - Call `save_progress(temp_filename, all_items)`
   - Update items_container: `items_container['items'] = all_items`
   - Increment item_id only if this was a new item (not an update)

2. Update print message to show items in temp file (not just accepted count)

### Step 16: Modify Item Rejection Logic

**Location**: Lines 372-373 (when `user_input == 'n'`)

**Changes**:
1. Instead of just printing "Item rejected":
   - Find item in `all_items` by item_id or source URL
   - Update its state to `"rejected"`
   - Keep all other fields (title, body, source, tag) for record-keeping
   - Call `save_progress(temp_filename, all_items)`
   - Update items_container: `items_container['items'] = all_items`
   - Print: "Item rejected and saved to progress file."

### Step 17: Add CSS Selector Error Handling

**Location**: Lines 254-258 (CSS selector input handling)

**Changes**:
1. After getting `user_selector` input (line 254):
   - Call `validate_css_selector(user_selector)`
   - If validation fails:
     - Print error message from validator
     - Continue to retry (go back to selector prompt)

2. Wrap `article_soup.select_one(user_selector)` in try-except (line 258):
   - Catch `Exception` or more specific BeautifulSoup exceptions
   - On exception:
     - Print: "[!] Error processing selector: {str(exception)}"
     - Print: "[*] Please try again or cancel."
     - Continue to retry (go back to selector prompt)

### Step 18: Add Error Handling in handle_field_edit()

**Location**: Lines 120-157 (handle_field_edit function)

**Changes**:
1. Around line 145 where `article_soup.select_one(selector)` is called:
   - Call `validate_css_selector(selector)` first
   - If invalid: Print error and return current_value without attempting select_one
   - Wrap select_one in try-except block
   - On exception: Print error message and return current_value

### Step 19: Modify Return Value of process_links()

**Location**: Line 377

**Changes**:
- Instead of returning just accepted_items
- Return `all_items` which includes accepted, rejected, and any pending items
- The finalize function will filter to only accepted items

### Step 20: Add Completion Logic

**Location**: After main processing loop in process_links() (before line 377)

**Changes**:
1. After processing all links:
   - Check if all items have state "accepted" or "rejected" (none pending)
   - If yes: Processing is complete
   - Print: "[+] All items processed."

2. Return `all_items` to main block

### Step 21: Update Final Output Logic in Main

**Location**: Lines 401-407

**Changes**:
1. Replace direct JSON writing with:
   - Call `finalize_output(temp_filename, final_filename, all_items)`
   - This function returns count of accepted items
   - Print: "Processing complete. {count} items saved to {final_filename}"

2. Handle case where no items were accepted:
   - If count is 0: Print message about no accepted items
   - Still create final file with empty array for consistency

### Step 22: Add Error Recovery for Corrupted Temp Files

**Location**: In `load_progress()` function

**Changes**:
1. If JSON decode fails:
   - Print: "[!] Temporary file appears corrupted."
   - Print: "Would you like to (1) start fresh or (2) abort? "
   - Get user input
   - If "1": Return None to trigger fresh start
   - If "2" or anything else: Call `sys.exit(1)`

### Step 23: Handle Item ID Synchronization

**Location**: In resume logic within process_links()

**Changes**:
1. When determining starting item_id for resume:
   - Count total items in all_items (accepted + rejected)
   - Find the pending item
   - The pending item keeps its existing ID
   - Next new item gets max(existing IDs) + 1

2. Ensure IDs remain sequential and don't duplicate

### Step 24: Test Edge Cases

**Testing scenarios to validate**:
1. Fresh start with no temp file
2. Resume from temp file with pending item
3. Ctrl+C during processing, then resume
4. Invalid CSS selector handling
5. Corrupted temp file recovery
6. Complete processing and verify temp file cleanup
7. Reject all items and verify output
8. Network error during article fetch (verify progress saved)

## Error Handling Strategy

### Critical Errors (Must Exit)
- Cannot fetch newsletter HTML
- Cannot determine issue number/date
- Cannot write to temp file repeatedly (disk full)

### Recoverable Errors (Allow Retry)
- Invalid CSS selector syntax
- BeautifulSoup exceptions during select_one()
- Network timeout on individual article fetch
- Invalid user input

### Data Integrity Safeguards
- Always save to temp file before risky operations
- Validate JSON structure when loading temp file
- Never delete temp file until final output successfully created
- Keep rejected items in temp file for potential recovery

## Performance Considerations

### File I/O Optimization
- Each save_progress() call writes full JSON (typically 10-50 KB)
- On modern SSD: <10ms per write
- User interaction time (seconds) dwarfs save time
- No optimization needed for this use case

### Memory Usage
- All items kept in memory (typical: 50-100 items)
- Each item ~500 bytes average
- Total memory: <50 KB for items
- No memory concerns for this dataset size

## Assumptions

1. **Single User**: Only one person processes a given issue at a time
2. **File System**: Standard POSIX-compliant filesystem with atomic writes
3. **JSON Size**: Newsletter items count stays under 1000 per issue
4. **Python Version**: Python 3.6+ (for f-strings and dict ordering)
5. **Interrupt Handling**: SIGINT (Ctrl+C) is the primary interrupt mechanism
6. **Network Reliability**: Transient failures acceptable, persistent failures may require manual intervention
7. **CSS Selector Complexity**: Basic validation sufficient (no need for full CSS parser)

## Migration Notes

### Backward Compatibility
- Existing JSON output format unchanged
- Old final JSON files remain valid
- Script can process issues that have old-format JSON files present
- No migration of old files needed

### Cleanup of Old Sessions
- Temp files persist until processing completes
- If user wants to restart issue from scratch:
  - Manually delete `.tmp.json` file before running script
  - Or add `--fresh` flag to ignore existing temp file (future enhancement)

## Security Considerations

### CSS Selector Injection
- User-provided CSS selectors passed to BeautifulSoup
- BeautifulSoup's select_one() is safe (doesn't execute code)
- Basic validation prevents obviously malicious input
- No remote code execution risk

### File Path Handling
- Temp filename derived from issue number and date (trusted sources)
- No user-provided paths
- Files written to current working directory only
- No directory traversal risk

## Future Enhancement Hooks

### Designed for Extension
1. **Undo functionality**: Rejected items preserved with full data
2. **Progress API**: `all_items` list can be exposed via HTTP endpoint
3. **Collaboration**: Temp file format supports merging from multiple users
4. **Analytics**: State transitions can be logged for usage analysis

### Not Designed For (Would Require Refactor)
1. **Distributed processing**: No locking or coordination mechanism
2. **Streaming processing**: Full newsletter must be fetchable upfront
3. **Partial saves**: Entire items list written on each save
