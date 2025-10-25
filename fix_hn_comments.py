#!/usr/bin/env python

import sys
import os
import re
import json
import requests
from bs4 import BeautifulSoup
from urllib.parse import urlparse, parse_qs

def get_newsletter_url_from_issue(issue_number):
    """Constructs the newsletter URL from an issue number."""
    return f"https://buttondown.com/hacker-newsletter/archive/hacker-newsletter-{issue_number}/"

def fetch_html(url):
    """Fetches and returns the HTML content of a URL."""
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        return response.text
    except requests.exceptions.RequestException as e:
        print(f"Error fetching URL {url}: {e}")
        return None

def main():
    if len(sys.argv) != 2:
        print("Usage: python fix_hn_comments.py <path_to_json_file>")
        sys.exit(1)

    json_filepath = sys.argv[1]
    if not os.path.exists(json_filepath):
        print(f"Error: File not found at '{json_filepath}'")
        sys.exit(1)

    # 1. Parse issue number from the filename
    filename = os.path.basename(json_filepath)
    match = re.search(r'hacker_newsletter_(\d+)_', filename)
    if not match:
        print(f"Error: Could not parse issue number from filename '{filename}'")
        sys.exit(1)
    
    issue_number = match.group(1)
    print(f"Detected issue number: {issue_number}")

    # 2. Re-fetch the newsletter HTML
    newsletter_url = get_newsletter_url_from_issue(issue_number)
    print(f"Fetching original newsletter from: {newsletter_url}")
    html_content = fetch_html(newsletter_url)
    if not html_content:
        sys.exit(1)
        
    soup = BeautifulSoup(html_content, 'html.parser')
    
    # 3. Load the existing JSON data
    with open(json_filepath, 'r') as f:
        data = json.load(f)

    updated_data = []
    items_fixed = 0

    # 4. Process each item in the JSON
    print("\nProcessing items...")
    for item in data:
        # Skip if the key already exists
        if 'HN_comments' in item:
            print(f"  - Skipping '{item['title'][:30]}...' (already has comments link)")
            updated_data.append(item)
            continue

        source_url = item.get('source')
        if not source_url:
            updated_data.append(item)
            continue
        
        # 5. Find the corresponding link in the newsletter HTML
        # We use `href*=` because the newsletter link has UTM parameters
        original_link_tag = soup.select_one(f"a[href*='{source_url}']")
        
        if not original_link_tag:
            print(f"  - WARNING: Could not find original link for '{item['title'][:30]}...'")
            updated_data.append(item)
            continue
            
        # The link tag is inside a <p> which also contains the comments link
        parent_p = original_link_tag.find_parent('p')
        if not parent_p:
            updated_data.append(item)
            continue

        # 6. Apply the corrected logic to find the comments link
        comments_link = parent_p.select_one("a:-soup-contains('comments')")
        
        if comments_link:
            hn_comments_full_url = comments_link.get("href")
            if hn_comments_full_url:
                parsed_url = urlparse(hn_comments_full_url)
                query_params = parse_qs(parsed_url.query)
                if 'id' in query_params:
                    hn_comments_url = f"https://news.ycombinator.com/item?id={query_params['id'][0]}"
                    item['HN_comments'] = hn_comments_url
                    print(f"  + Fixed '{item['title'][:30]}...'")
                    items_fixed += 1
        
        updated_data.append(item)

    # 7. Save the updated data to a new file
    if items_fixed > 0:
        base, ext = os.path.splitext(json_filepath)
        output_filepath = f"{base}_fixed{ext}"
        
        with open(output_filepath, 'w') as f:
            json.dump(updated_data, f, indent=2)
            
        print(f"\nProcessing complete. {items_fixed} items updated.")
        print(f"Fixed data saved to: {output_filepath}")
    else:
        print("\nProcessing complete. No items needed fixing.")

if __name__ == "__main__":
    main()
