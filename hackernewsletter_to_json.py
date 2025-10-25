#!/usr/bin/env python

import sys
import signal
import requests
from bs4 import BeautifulSoup
import json
from urllib.parse import urlparse, parse_qs
import webbrowser
import os
import subprocess
import shlex

# --- Import and configure the Gemini API ---
try:
    import google.generativeai as genai
    from dotenv import load_dotenv
except ImportError:
    print("Error: The 'google-generativeai' library is not installed.")
    print("Please install it by running: pip install google-generativeai")
    sys.exit(1)

load_dotenv()

GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")
if not GEMINI_API_KEY:
    print("Error: The GEMINI_API_KEY environment variable is not set.")
    print("Please get an API key from Google AI Studio and set the environment variable.")
    sys.exit(1)

genai.configure(api_key=GEMINI_API_KEY)

def check_pandoc_installed():
    """
    Checks if Pandoc is installed on the system.
    Exits gracefully with installation instructions if not found.
    """
    try:
        result = subprocess.run(['pandoc', '--version'],
                              capture_output=True,
                              timeout=5)
        if result.returncode == 0:
            return True
    except FileNotFoundError:
        pass
    except Exception:
        pass

    # Pandoc not found - show installation instructions
    print("\n[!] Error: Pandoc is required but not installed.")
    print("\nPlease install Pandoc:")
    print("  macOS:        brew install pandoc")
    print("  Ubuntu/Debian: sudo apt-get install pandoc")
    print("  Fedora/RHEL:   sudo yum install pandoc")
    print("  Windows:       Download from https://pandoc.org/installing.html")
    print("\nAfter installation, run this script again.")
    sys.exit(1)

def get_newsletter_url(arg):
    """
    Constructs the full newsletter URL from a command-line argument.
    The command-line argument can be either a full URL or just the issue number.
    """
    if arg.isdigit():
        return f"https://buttondown.com/hacker-newsletter/archive/hacker-newsletter-{arg}/"
    return arg

def get_newsletter_content(url):
    """
    Fetches the HTML content of the newsletter page.
    """
    try:
        response = requests.get(url)
        response.raise_for_status()
        return response.text
    except requests.exceptions.RequestException as e:
        print(f"Error fetching newsletter: {e}")
        sys.exit(1)

def get_issue_details(soup):
    """
    Parses the newsletter's HTML to extract the issue number and date.
    These details are used for naming the output file.
    """
    issue_span = soup.find("span", id="issue")
    if issue_span:
        issue_text = issue_span.get_text(strip=True)
        parts = issue_text.split("//")
        issue_number = parts[0].replace("Issue", "").replace("#", "").strip()
        issue_date = parts[1].strip()
        return issue_number, issue_date
    return None, None

def build_temp_filename(issue_number, issue_date):
    """
    Constructs the temporary filename for in-progress processing.
    """
    return f"hacker_newsletter_{issue_number}_{issue_date}.tmp.json"

def build_final_filename(issue_number, issue_date):
    """
    Constructs the final output filename.
    """
    return f"hacker_newsletter_{issue_number}_{issue_date}.json"

def check_for_resume_file(temp_filename):
    """
    Checks if a temporary resume file exists.
    """
    return os.path.exists(temp_filename)

def load_progress(temp_filename):
    """
    Loads progress from a temporary file.
    Returns list of items on success, None on error.
    """
    try:
        with open(temp_filename, 'r') as f:
            items = json.load(f)
        return items
    except json.JSONDecodeError as e:
        print(f"[!] Temporary file appears corrupted: {e}")
        user_choice = input("Would you like to (1) start fresh or (2) abort? ")
        if user_choice == "1":
            # Rename corrupted file for debugging
            corrupted_filename = temp_filename.replace('.tmp.json', '.corrupted.json')
            try:
                os.rename(temp_filename, corrupted_filename)
                print(f"[*] Corrupted file renamed to {corrupted_filename}")
            except:
                pass
            return None
        else:
            sys.exit(1)
    except Exception as e:
        print(f"[!] Error loading progress file: {e}")
        return None

def display_resume_summary(items, total_newsletter_items):
    """
    Displays a summary of the resume state.
    """
    accepted = sum(1 for item in items if item.get('state') == 'accepted')
    rejected = sum(1 for item in items if item.get('state') == 'rejected')
    remaining = total_newsletter_items - (accepted + rejected)
    print(f"\nFound in-progress file: {accepted} accepted, {rejected} rejected, {remaining} remaining")

def find_resume_point(items):
    """
    Finds the item with pending state.
    Returns the item dictionary if found, None otherwise.
    """
    for item in items:
        if item.get('state') == 'pending':
            return item
    return None

def save_progress(temp_filename, items):
    """
    Saves current progress to temporary file.
    """
    try:
        with open(temp_filename, 'w') as f:
            json.dump(items, f, indent=2)
    except Exception as e:
        print(f"[!] Error saving progress: {e}")

def mark_item_pending(items, new_item):
    """
    Adds a new item with pending state to the items list.
    """
    new_item['state'] = 'pending'
    items.append(new_item)
    return items

def update_item_state(items, item_id, state):
    """
    Updates the state of an existing item by ID.
    """
    for item in items:
        if item.get('id') == item_id:
            item['state'] = state
            break
    return items

def find_item_by_id(items, item_id):
    """
    Finds an item in the list by ID.
    Returns the item dictionary if found, None otherwise.
    """
    for item in items:
        if item.get('id') == item_id:
            return item
    return None

def finalize_output(temp_filename, final_filename, items):
    """
    Creates final output file by removing state properties and cleaning up temp file.
    Returns count of accepted items.
    """
    # Filter only accepted items and remove state property
    accepted_items = []
    for item in items:
        if item.get('state') == 'accepted':
            # Create copy without state key
            final_item = {k: v for k, v in item.items() if k != 'state'}
            accepted_items.append(final_item)

    # Write final output
    with open(final_filename, 'w') as f:
        json.dump(accepted_items, f, indent=2)

    # Delete temp file
    try:
        os.remove(temp_filename)
    except:
        pass

    return len(accepted_items)

def validate_css_selector(selector):
    """
    Validates CSS selector syntax.
    Returns tuple: (is_valid: bool, error_message: str or None)
    """
    # Check if empty or whitespace
    if not selector or not selector.strip():
        return (False, "Selector cannot be empty")

    # Check for dangerous characters
    dangerous_chars = [';', '{', '}']
    for char in dangerous_chars:
        if char in selector:
            return (False, f"Selector contains invalid character: {char}")

    # Check reasonable length
    if len(selector) > 500:
        return (False, "Selector too long (max 500 characters)")

    # Try to test selector with BeautifulSoup
    try:
        test_soup = BeautifulSoup("<html><body></body></html>", "html.parser")
        test_soup.select_one(selector)
        return (True, None)
    except Exception as e:
        return (False, f"Invalid CSS selector syntax: {str(e)}")

def normalize_selector_input(raw_input):
    """
    Normalizes CSS selector input by removing quotes and whitespace.
    Accepts selectors with or without quotes (compatible with Chrome DevTools copy).

    Examples:
        '  #article > div.content  ' -> '#article > div.content'
        '"#article > div.content"' -> '#article > div.content'
        "'main article.post'" -> 'main article.post'
    """
    # Strip leading and trailing whitespace
    stripped = raw_input.strip()

    # Check if starts and ends with matching quotes
    if len(stripped) >= 2:
        if (stripped[0] == '"' and stripped[-1] == '"') or \
           (stripped[0] == "'" and stripped[-1] == "'"):
            # Remove outer quotes
            return stripped[1:-1]

    # Return as-is if not quoted
    return stripped

def convert_html_to_markdown(html_content):
    """
    Converts HTML content to Markdown using Pandoc subprocess.

    Args:
        html_content: HTML string to convert

    Returns:
        Tuple of (markdown_string, error_message)
        - Success: (markdown_string, None)
        - Failure: (None, error_message)
    """
    try:
        result = subprocess.run(
            ['pandoc', '-f', 'html', '-t', 'markdown'],
            input=html_content.encode('utf-8'),
            capture_output=True,
            timeout=30
        )

        if result.returncode == 0:
            markdown_output = result.stdout.decode('utf-8')
            if not markdown_output or not markdown_output.strip():
                return (None, "Pandoc returned empty content")
            return (markdown_output, None)
        else:
            stderr = result.stderr.decode('utf-8')
            return (None, f"Pandoc error: {stderr}")

    except subprocess.TimeoutExpired:
        return (None, "Pandoc conversion timed out")
    except FileNotFoundError:
        return (None, "Pandoc not found (this shouldn't happen after startup check)")
    except Exception as e:
        return (None, f"Unexpected error: {str(e)}")

def extract_content_with_selector(html_content, css_selector):
    """
    Extracts HTML content matching a CSS selector.

    Args:
        html_content: HTML string to search
        css_selector: CSS selector to match

    Returns:
        Tuple of (extracted_html, error_message)
        - Success: (html_string, None)
        - Invalid selector: (None, error_message)
        - No match: (None, "Selector matched no elements")
    """
    # Normalize the selector input
    normalized_selector = normalize_selector_input(css_selector)

    # Validate selector syntax
    is_valid, error_msg = validate_css_selector(normalized_selector)
    if not is_valid:
        return (None, error_msg)

    # Parse HTML and try to extract
    try:
        soup = BeautifulSoup(html_content, "html.parser")
        element = soup.select_one(normalized_selector)

        if element is None:
            return (None, "Selector matched no elements")

        # Return HTML string including all child nodes
        return (str(element), None)

    except Exception as e:
        return (None, f"Error processing selector: {str(e)}")

def retry_synopsis_with_selector(article_soup, response_html, article_url):
    """
    Orchestrates the CSS selector-based retry workflow.

    Args:
        article_soup: BeautifulSoup object of the article
        response_html: Raw HTML string from requests response
        article_url: Article URL for display

    Returns:
        New synopsis string if successful, None if user cancels or process fails
    """
    # Prompt for CSS selector
    print("\nEnter CSS selector (e.g., #article > div.content):")
    user_input = input("> ").strip()

    if not user_input:
        return None  # User canceled

    # Extract HTML with selector
    print("[*] Extracting content with selector...")
    extracted_html, error_msg = extract_content_with_selector(response_html, user_input)

    if error_msg:
        print(f"[!] {error_msg}")
        # Offer manual HTML paste fallback
        return manual_html_paste_fallback()

    print("[+] Content extracted successfully")

    # Convert to Markdown
    print("[*] Converting HTML to Markdown...")
    markdown_content, error_msg = convert_html_to_markdown(extracted_html)

    if error_msg:
        print(f"[!] {error_msg}")
        # Offer manual HTML paste fallback
        return manual_html_paste_fallback()

    if not markdown_content or not markdown_content.strip():
        print("[!] Warning: Pandoc returned empty content")
        # Offer manual HTML paste fallback
        return manual_html_paste_fallback()

    print("[+] Markdown conversion complete")

    # Generate LLM synopsis
    print("[*] Fetching LLM synopsis from selector-based content...")
    llm_synopsis = get_llm_synopsis(markdown_content)

    if not llm_synopsis:
        print("[!] Failed to generate synopsis from LLM")
        return None

    return llm_synopsis

def read_multiline_input():
    """
    Reads multiline input from user. Offers two methods:
    1. Paste directly (for smaller content)
    2. Load from file (for large content that may exceed paste buffer)

    Returns:
        String containing all input lines, or None if no input provided
    """
    print("\n    Choose input method:")
    print("    [1] Paste HTML directly (then type 'END' on new line)")
    print("    [2] Load from temp file")
    print("    [Enter] Cancel")

    choice = input("    > ").strip()

    if choice == '2':
        # File-based input
        print("\n    Save your HTML to a temporary file, then provide the path.")
        print("    Example: /tmp/article.html")
        file_path = input("    File path: ").strip()

        if not file_path:
            return None

        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read().strip()
                if content:
                    print(f"    [+] Loaded {len(content)} characters from file")
                    return content
                else:
                    print("    [!] File is empty")
                    return None
        except FileNotFoundError:
            print(f"    [!] File not found: {file_path}")
            return None
        except Exception as e:
            print(f"    [!] Error reading file: {e}")
            return None

    elif choice == '1':
        # Direct paste input
        print("\n    Paste your HTML content below, then type 'END' on a new line:")
        print("    (Or press Ctrl+D / Ctrl+Z to finish)")
        lines = []

        while True:
            try:
                line = input()
                # Check if user typed END to finish
                if line.strip() == 'END':
                    break
                lines.append(line)
            except EOFError:
                # User pressed Ctrl+D / Ctrl+Z
                break

        content = '\n'.join(lines).strip()
        if content:
            print(f"    [+] Received {len(content)} characters")
        return content if content else None
    else:
        # Cancel
        return None

def manual_html_paste_fallback():
    """
    Fallback function for manual HTML paste when selector fails.

    Returns:
        Synopsis string if successful, None if user cancels or fails
    """
    print("[*] Please paste HTML content manually (or press Enter twice to skip):")
    pasted_html = read_multiline_input()

    if not pasted_html:
        return None  # User skipped

    # Convert pasted HTML to Markdown
    markdown_content, error_msg = convert_html_to_markdown(pasted_html)

    if error_msg:
        print(f"[!] {error_msg}")
        return None

    if not markdown_content or not markdown_content.strip():
        print("[!] Warning: Pandoc returned empty content")
        return None

    # Generate LLM synopsis from pasted content
    print("[*] Fetching LLM synopsis from pasted content...")
    llm_synopsis = get_llm_synopsis(markdown_content)

    if not llm_synopsis:
        print("[!] Failed to generate synopsis from LLM")
        return None

    return llm_synopsis

def setup_signal_handler(temp_filename, items_container):
    """
    Sets up signal handler for graceful interrupt (Ctrl+C).
    """
    def signal_handler(signum, frame):
        print("\n[!] Interrupt received. Saving progress...")
        save_progress(temp_filename, items_container['items'])
        print("Progress saved. Run script again to resume.")
        sys.exit(0)

    signal.signal(signal.SIGINT, signal_handler)

def build_newsletter_links_list(soup):
    """
    Extracts all processable links from the newsletter upfront.
    Returns list of link dictionaries.
    """
    content_cell = soup.select_one("#content tr:nth-child(3) td")
    if not content_cell:
        return []

    sections = content_cell.find_all("h2")
    if not sections:
        return []

    newsletter_links = []

    for section in sections:
        section_name = section.get_text(strip=True).replace("#", "").strip().lower()
        if section_name in ["sponsor", "classifieds"]:
            continue

        for sibling in section.find_next_siblings():
            if sibling.name == "h2":
                break
            if sibling.name == "p":
                link = sibling.find("a")
                if not link:
                    continue
                if sibling.find("span", string="sponsored"):
                    continue

                title_text = link.get_text(strip=True)
                article_url = link.get("href")
                if not article_url:
                    continue

                newsletter_links.append({
                    "section": section_name,
                    "url": article_url,
                    "title_text": title_text,
                    "sibling": sibling
                })

    return newsletter_links

def find_main_content_container(soup):
    main_content = soup.find(['main', 'article'])
    if main_content: return main_content
    main_content = soup.find('div', role=['main', 'article'])
    if main_content: return main_content
    h1_tag = soup.find('h1')
    if h1_tag:
        parent_div = h1_tag.find_parent('div')
        if parent_div: return parent_div
    return soup.find('body')

def find_lead_paragraph(soup):
    main_content_container = find_main_content_container(soup)
    if main_content_container:
        lead_paragraph = main_content_container.find('p')
        if lead_paragraph: return lead_paragraph
    return None

# --- Functions for LLM integration ---
def extract_main_body_text(article_soup):
    """
    Extracts the main text content from a parsed article page.
    """
    container = find_main_content_container(article_soup)
    if container:
        # Use a space separator to avoid words running together
        return container.get_text(separator=' ', strip=True)
    return None

def get_llm_synopsis(article_text):
    """
    Sends article text to the Gemini Flash LLM to generate a synopsis.
    """
    system_prompt = (
        "You are a helpful AI assistant. Your role is to provide a synopsis for the provided body text "
        "of an article extracted by a Python script. The synopsis must be concise and directly address "
        "the core content of the article. It should be formatted as a single line of text with all "
        "line breaks converted to their `\\n` character equivalents. Your response must strictly "
        "follow these instructions without any deviation."
    )
    
    full_prompt = f"{system_prompt}\n\nARTICLE BODY TEXT:\n---\n{article_text}"

    try:
        model = genai.GenerativeModel('gemini-2.5-flash')
        response = model.generate_content(full_prompt)
        # Clean up the response to ensure it's a single line as requested
        synopsis = response.text.replace('\n', ' ').replace('\r', '').strip()
        return synopsis
    except Exception as e:
        print(f"\n[!] An error occurred while communicating with the Gemini API: {e}")
        return None

# --- CUSTOM FIELD EDITING ---

def handle_field_edit(field_name, current_value, article_soup, raw_html=None):
    """
    Handles the interactive editing of a field (Title or Synopsis).
    Allows user to either paste text or provide a CSS selector.

    Args:
        field_name: Name of the field being edited
        current_value: Current value of the field
        article_soup: BeautifulSoup object of the article
        raw_html: Optional raw HTML string (required for Synopsis with Pandoc conversion)
    """
    print(f"\n--- Editing {field_name} ---")
    print(f"Current: {current_value[:100]}...")

    edit_method = input("Edit by [p]asting text or using a CSS [s]elector? (any other key to cancel): ").lower()

    if edit_method == 'p':
        new_value_text = input("Paste new text and press Enter: \n")
        if new_value_text.strip():
            print(f"[+] {field_name} updated.")
            return new_value_text.strip()
        else:
            print("[*] No text pasted. No changes made.")
            return current_value

    elif edit_method == 's':
        selector = input("Enter the CSS selector: ")
        if not selector:
            print("[*] No selector provided. No changes made.")
            return current_value

        # For Synopsis field, use Pandoc conversion; for Title, use text extraction
        if field_name == "Synopsis" and raw_html:
            # Extract HTML and convert to Markdown for Synopsis
            extracted_html, error_msg = extract_content_with_selector(raw_html, selector)
            if error_msg:
                print(f"[!] {error_msg}")
                print("[*] No changes made.")
                return current_value

            # Convert to Markdown
            markdown_content, conv_error = convert_html_to_markdown(extracted_html)
            if conv_error:
                print(f"[!] {conv_error}")
                print("[*] No changes made.")
                return current_value

            if not markdown_content or not markdown_content.strip():
                print("[!] Warning: Pandoc returned empty content")
                print("[*] No changes made.")
                return current_value

            print(f"[+] {field_name} updated from selector.")
            print(f"    New value: {markdown_content[:100]}...")
            return markdown_content

        else:
            # For Title or when raw_html not provided, use text extraction
            is_valid, error_msg = validate_css_selector(selector)
            if not is_valid:
                print(f"[!] {error_msg}")
                print("[*] No changes made.")
                return current_value

            try:
                element = article_soup.select_one(selector)
                if element:
                    new_value = element.get_text(strip=True)
                    print(f"[+] {field_name} updated from selector.")
                    print(f"    New value: {new_value[:100]}...")
                    return new_value
                else:
                    print(f"[!] Selector '{selector}' did not find any elements. No changes made.")
                    return current_value
            except Exception as e:
                print(f"[!] Error processing selector: {str(e)}")
                print("[*] No changes made.")
                return current_value

    else:
        print(f"[*] Canceled editing {field_name}.")
        return current_value

# --- LINK PROCESSING FUNCTION ---
def process_links(soup, temp_filename, existing_items, resume_mode, newsletter_links, issue_number, issue_date):
    """
    Iterates through the newsletter sections and processes each link.

    Args:
        soup: BeautifulSoup object of the newsletter
        temp_filename: Path to temporary JSON file for progress saving
        existing_items: List of previously processed items (if resuming)
        resume_mode: Boolean indicating if resuming from existing progress
        newsletter_links: Pre-built list of newsletter link dictionaries
        issue_number: Newsletter issue number
        issue_date: Newsletter issue date
    """
    if not newsletter_links:
        print("Error: No newsletter links found.")
        return []

    # Initialize all_items based on resume mode
    if resume_mode:
        all_items = existing_items
    else:
        all_items = []

    # Determine starting item_id
    if all_items:
        # Find highest existing ID and add 1
        max_id = max([int(item.get('id', '0')) for item in all_items])
        item_id = max_id + 1
    else:
        item_id = 1

    # Create items container for signal handler
    items_container = {'items': all_items}
    setup_signal_handler(temp_filename, items_container)

    # Track current section for display purposes
    current_section = None

    # Process each link from the pre-built newsletter links list
    for link_data in newsletter_links:
        section_name = link_data["section"]
        article_url = link_data["url"]
        title_text = link_data["title_text"]
        sibling = link_data["sibling"]

        # Display section header when it changes
        if current_section != section_name:
            current_section = section_name
            print(f"\nProcessing section: {section_name.title()}")

        # Clean URL for comparison (same way we do in acceptance logic)
        clean_url = article_url.split('?')[0]
        if clean_url.endswith('/'):
            clean_url = clean_url[:-1]

        # Check if this item already exists in all_items by matching source URL
        existing_item = None
        for item in all_items:
            item_source = item.get('source', '')
            if item_source == clean_url:
                existing_item = item
                break

        # Skip if already processed (accepted or rejected)
        if existing_item:
            if existing_item.get('state') in ['accepted', 'rejected']:
                item_title = existing_item.get('title', '')[:50]
                print(f"[*] Skipping already processed item: {item_title}...")
                continue
            elif existing_item.get('state') == 'pending':
                item_title = existing_item.get('title', '')[:50]
                print(f"[*] Resuming from: {item_title}...")
                # We'll continue processing this item below
                # Use the existing item's ID
                current_item_id = existing_item.get('id')
            else:
                # Unknown state, treat as new
                current_item_id = f"{item_id:02}"
                item_id += 1
        else:
            # New item
            current_item_id = f"{item_id:02}"
            item_id += 1

        # Create or update preliminary item with pending state before fetching
        if not existing_item:
            # New item - create preliminary entry
            preliminary_item = {
                "id": current_item_id,
                "title": title_text,
                "body": "",
                "source": clean_url,
                "tag": f"hackernewsletter-{section_name.replace(' ', '-')}"
            }
            mark_item_pending(all_items, preliminary_item)
        else:
            # Updating existing pending item
            update_item_state(all_items, current_item_id, "pending")

        # Save progress before fetching (in case of network issues)
        save_progress(temp_filename, all_items)
        items_container['items'] = all_items

        try:
            response = requests.get(article_url, timeout=10)
            page_content = response.text
            article_soup = BeautifulSoup(page_content, "html.parser")

            is_generic_article = False

            if "news.ycombinator.com" in article_url:
                title_element = article_soup.select_one(".fatitem .titleline > a")
                post_title = title_element.get_text(strip=True) if title_element else title_text
                toptext_div = article_soup.select_one(".fatitem tr:nth-of-type(3) .toptext")
                synopsis = toptext_div.get_text(strip=True) if toptext_div else ""
            elif "github.com" in article_url:
                readme_article = article_soup.find("article", class_="markdown-body")
                h1 = readme_article.find("h1") if readme_article else None
                post_title = h1.get_text(strip=True) if h1 else title_text
                about_section = article_soup.select_one("div.Layout-sidebar h2:-soup-contains('About')")
                if about_section and about_section.find_next_sibling("p"):
                    synopsis = about_section.find_next_sibling("p").get_text(strip=True)
                else:
                    readme_p = readme_article.find("p") if readme_article else None
                    synopsis = readme_p.get_text(strip=True) if readme_p else ""
            else:
                is_generic_article = True
                h1 = article_soup.find("h1")
                post_title = h1.get_text(strip=True) if h1 else title_text
                lead_p_element = find_lead_paragraph(article_soup)
                synopsis = lead_p_element.get_text(strip=True) if lead_p_element else ""

            current_title = post_title
            current_synopsis = synopsis

            while True:
                print("\n" + "="*50)
                print(f"Title: {current_title}")
                print(f"Synopsis: {current_synopsis[:200]}...")
                print(f"Source: {article_url.split('?')[0]}")

                prompt_text = "Accept this item? (y/n/v to view & edit"
                if is_generic_article:
                    prompt_text += " / g to generate synopsis): "
                else:
                    prompt_text += "): "
                user_input = input(prompt_text).lower()

                if user_input == 'g' and is_generic_article:
                    print("\n[+] Extracting main body text for LLM...")
                    main_text = extract_main_body_text(article_soup)

                    # --- MODIFICATION START: New workflow for failed extraction ---
                    if not main_text:
                        print("\n[!] Could not automatically extract main body text.")
                        user_choice = input("    Would you like to [v]iew the page and provide a CSS selector? (any other key to cancel): ").lower()

                        if user_choice == 'v':
                            print(f"    Opening {article_url} in your browser...")
                            webbrowser.open(article_url)

                            user_selector = input("    Enter the CSS selector for the main article content (e.g., 'article.post-content'): ")

                            if user_selector:
                                # Extract HTML content with selector
                                print(f"    [*] Attempting to extract content with selector: '{user_selector}'")
                                extracted_html, error_msg = extract_content_with_selector(page_content, user_selector)

                                if error_msg:
                                    print(f"[!] {error_msg}")
                                    # Offer manual HTML paste fallback
                                    print("    [*] Would you like to paste HTML content manually? (y/n): ")
                                    paste_choice = input("    > ").lower()
                                    if paste_choice == 'y':
                                        pasted_html = read_multiline_input()
                                        if pasted_html:
                                            markdown_content, conv_error = convert_html_to_markdown(pasted_html)
                                            if conv_error:
                                                print(f"    [!] {conv_error}")
                                                print("    [*] Returning to main prompt.")
                                                continue
                                            if not markdown_content or not markdown_content.strip():
                                                print("    [!] Warning: Pandoc returned empty content")
                                                print("    [*] Returning to main prompt.")
                                                continue
                                            main_text = markdown_content
                                            print("    [+] Content converted successfully")
                                        else:
                                            print("    [*] No content pasted. Returning to main prompt.")
                                            continue
                                    else:
                                        print("    [*] Returning to main prompt.")
                                        continue
                                else:
                                    # Successful extraction - convert to Markdown
                                    print("    [+] Content extracted successfully")
                                    print("    [*] Converting HTML to Markdown...")
                                    markdown_content, conv_error = convert_html_to_markdown(extracted_html)

                                    if conv_error:
                                        print(f"    [!] {conv_error}")
                                        # Offer manual HTML paste fallback
                                        print("    [*] Would you like to paste HTML content manually? (y/n): ")
                                        paste_choice = input("    > ").lower()
                                        if paste_choice == 'y':
                                            pasted_html = read_multiline_input()
                                            if pasted_html:
                                                markdown_content, conv_error2 = convert_html_to_markdown(pasted_html)
                                                if conv_error2:
                                                    print(f"    [!] {conv_error2}")
                                                    print("    [*] Returning to main prompt.")
                                                    continue
                                                if not markdown_content or not markdown_content.strip():
                                                    print("    [!] Warning: Pandoc returned empty content")
                                                    print("    [*] Returning to main prompt.")
                                                    continue
                                                main_text = markdown_content
                                                print("    [+] Content converted successfully")
                                            else:
                                                print("    [*] No content pasted. Returning to main prompt.")
                                                continue
                                        else:
                                            print("    [*] Returning to main prompt.")
                                            continue
                                    elif not markdown_content or not markdown_content.strip():
                                        print("    [!] Warning: Pandoc returned empty content")
                                        print("    [*] Returning to main prompt.")
                                        continue
                                    else:
                                        # Success!
                                        main_text = markdown_content
                                        print("    [+] Markdown conversion complete")
                            else:
                                # User didn't provide a selector.
                                print("[*] No selector provided. Returning to main prompt.")
                                continue # Go back to the main y/n/v/g prompt
                        else:
                            # User canceled the manual process.
                            print("[*] Manual extraction canceled. Returning to main prompt.")
                            continue # Go back to the main y/n/v/g prompt
                    # --- MODIFICATION END ---

                    print("[+] Sending text to Gemini for summarization... (This may take a moment)")
                    llm_synopsis = get_llm_synopsis(main_text)

                    if not llm_synopsis:
                        print("[!] Failed to generate synopsis. Please try again or edit manually.")
                        continue

                    while True:
                        print("\n--- LLM Generated Synopsis ---")
                        print(llm_synopsis)
                        print("----------------------------")
                        sub_choice = input("Action? ([s]et, [y]es, [n]o, [v]iew/edit, [r]etry with selector): ").lower()

                        if sub_choice == 's':
                            print("[+] Synopsis set. Please confirm your final decision.")
                            current_synopsis = llm_synopsis
                            final_decision = ""
                            while final_decision not in ['y', 'n']:
                                final_decision = input("Accept item with new synopsis? (y/n): ").lower()
                            user_input = final_decision
                            break

                        elif sub_choice == 'y':
                            print("[+] Accepting item with LLM-generated synopsis.")
                            current_synopsis = llm_synopsis
                            user_input = 'y'
                            break

                        elif sub_choice == 'r':
                            # Handle retry with selector
                            retry_synopsis = retry_synopsis_with_selector(article_soup, page_content, article_url)
                            if retry_synopsis is None:
                                print("[*] Retry canceled. Returning to menu.")
                                continue  # Return to menu
                            else:
                                # Update the synopsis and continue loop to show new synopsis
                                llm_synopsis = retry_synopsis
                                continue

                        elif sub_choice in ['n', 'v']:
                            user_input = sub_choice
                            if sub_choice == 'n': print("[*] Rejecting item.")
                            break
                        else:
                            print("[!] Invalid choice. Please enter s, y, n, v, or r.")

                    if user_input in ['y', 'n']:
                        break

                if user_input == 'v':
                    print(f"Opening {article_url} in your browser...")
                    webbrowser.open(article_url)

                    while True:
                        print("\n--- Edit Menu ---")
                        print(f"  [1] Edit Title")
                        print(f"  [2] Edit Synopsis")
                        print(f"  [3] Generate synopsis with CSS selector")
                        print(f"  [b] Back to accept/reject prompt")
                        edit_choice = input("Enter your choice: ").lower()

                        if edit_choice == '1':
                            current_title = handle_field_edit("Title", current_title, article_soup)
                        elif edit_choice == '2':
                            current_synopsis = handle_field_edit("Synopsis", current_synopsis, article_soup, page_content)
                        elif edit_choice == '3':
                            # Handle synopsis generation with CSS selector
                            print("[*] Opening article in browser...")
                            webbrowser.open(article_url)
                            generated_synopsis = retry_synopsis_with_selector(article_soup, page_content, article_url)

                            if generated_synopsis is None:
                                print("[*] Synopsis generation canceled.")
                            else:
                                print("[+] Synopsis generated successfully")
                                print(f"\nGenerated synopsis:\n{generated_synopsis}\n")
                                set_choice = input("Action? ([s]et as current synopsis, [c]ancel): ").lower()
                                if set_choice == 's':
                                    current_synopsis = generated_synopsis
                                    print("[+] Synopsis updated")
                                else:
                                    print("[*] Synopsis not changed")
                        elif edit_choice == 'b':
                            print("[*] Returning to main prompt...")
                            break
                        else:
                            print("[!] Invalid choice. Please enter 1, 2, 3, or b.")

                    continue

                elif user_input in ['y', 'n']:
                    break

                else:
                    if user_input != 'g':
                        print("Invalid input. Please enter 'y', 'n', 'v', or 'g'.")

            # Step 15: Handle acceptance
            if user_input == 'y':
                source_url = article_url.split('?')[0]
                if source_url.endswith('/'):
                    source_url = source_url[:-1]

                comments_link = sibling.select_one("a:-soup-contains('comments')")
                hn_comments_url = ""
                if comments_link:
                    hn_comments_full_url = comments_link.get("href")
                    if hn_comments_full_url:
                        parsed_url = urlparse(hn_comments_full_url)
                        query_params = parse_qs(parsed_url.query)
                        if 'id' in query_params:
                            hn_comments_url = f"https://news.ycombinator.com/item?id={query_params['id'][0]}"

                item = {
                    "id": current_item_id,
                    "title": current_title,
                    "body": current_synopsis,
                    "source": source_url,
                    "tag": f"hackernewsletter-{section_name.replace(' ', '-')}",
                    "state": "accepted"
                }
                if "news.ycombinator.com" not in source_url and hn_comments_url:
                    item["HN_comments"] = hn_comments_url

                # Find and update item in all_items
                existing_in_all = find_item_by_id(all_items, current_item_id)
                if existing_in_all:
                    # Update existing item
                    existing_in_all.update(item)
                else:
                    # This shouldn't happen since we created preliminary item, but handle it
                    all_items.append(item)

                # Save progress
                save_progress(temp_filename, all_items)
                items_container['items'] = all_items

                accepted_count = sum(1 for i in all_items if i.get('state') == 'accepted')
                print(f"Item accepted. Total accepted: {accepted_count}")

            # Step 16: Handle rejection
            else:
                # Find item in all_items and update state to rejected
                existing_in_all = find_item_by_id(all_items, current_item_id)
                if existing_in_all:
                    existing_in_all['state'] = 'rejected'
                    existing_in_all['title'] = current_title
                    existing_in_all['body'] = current_synopsis
                else:
                    # Create rejected item if it doesn't exist
                    rejected_item = {
                        "id": current_item_id,
                        "title": current_title,
                        "body": current_synopsis,
                        "source": clean_url,
                        "tag": f"hackernewsletter-{section_name.replace(' ', '-')}",
                        "state": "rejected"
                    }
                    all_items.append(rejected_item)

                # Save progress
                save_progress(temp_filename, all_items)
                items_container['items'] = all_items

                print("Item rejected and saved to progress file.")

        except requests.exceptions.RequestException as e:
            print(f"Could not process link: {article_url} - {e}")

    # Step 20: Add completion logic
    print("\n[+] All items processed.")
    return all_items

if __name__ == "__main__":
    if len(sys.argv) != 2:
        print("Usage: python script.py <newsletter_url_or_issue_number>")
        sys.exit(1)

    newsletter_arg = sys.argv[1]
    newsletter_url = get_newsletter_url(newsletter_arg)
    
    print(f"Fetching newsletter from: {newsletter_url}")
    html_content = get_newsletter_content(newsletter_url)
    
    soup = BeautifulSoup(html_content, "html.parser")
    
    issue_number, issue_date = get_issue_details(soup)
    if not issue_number or not issue_date:
        print("Could not determine issue number and date.")
        sys.exit(1)

    # Check Pandoc installation
    check_pandoc_installed()

    print(f"Processing Hacker Newsletter Issue #{issue_number} from {issue_date}")

    # Build filenames
    temp_filename = build_temp_filename(issue_number, issue_date)
    final_filename = build_final_filename(issue_number, issue_date)

    # Build newsletter links list upfront
    newsletter_links = build_newsletter_links_list(soup)
    total_newsletter_items = len(newsletter_links)

    # Check for resume file
    resume_mode = False
    existing_items = []

    if check_for_resume_file(temp_filename):
        loaded_items = load_progress(temp_filename)
        if loaded_items is not None:
            existing_items = loaded_items
            display_resume_summary(existing_items, total_newsletter_items)
            resume_mode = True
        else:
            # Load failed, starting fresh
            existing_items = []
            resume_mode = False

    # Process links with new parameters
    all_items = process_links(soup, temp_filename, existing_items, resume_mode, newsletter_links, issue_number, issue_date)

    # Finalize output
    if all_items:
        accepted_count = finalize_output(temp_filename, final_filename, all_items)
        if accepted_count > 0:
            print(f"\nProcessing complete. {accepted_count} items saved to {final_filename}")
        else:
            print(f"\nProcessing complete. No items were accepted.")
    else:
        print("\nNo items were processed.")
