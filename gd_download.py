#!/usr/bin/env python3
"""
Google Drive Downloader
Downloads files from Google Drive sharing links.
"""

import os
import re
import sys

import gdown


def extract_file_id(url: str) -> str | None:
    """Extract file ID from Google Drive URL."""
    # Pattern 1: https://drive.google.com/file/d/FILE_ID/view
    match = re.search(r"/file/d/([a-zA-Z0-9_-]+)", url)
    if match:
        return match.group(1)

    # Pattern 2: https://drive.google.com/uc?id=FILE_ID
    match = re.search(r"[?&]id=([a-zA-Z0-9_-]+)", url)
    if match:
        return match.group(1)

    # Pattern 3: https://drive.google.com/open?id=FILE_ID
    match = re.search(r"/open\?id=([a-zA-Z0-9_-]+)", url)
    if match:
        return match.group(1)

    return None


def download(url: str, output: str | None = None) -> str | None:
    """Download file from Google Drive."""

    file_id = extract_file_id(url)
    if not file_id:
        print("Error: Could not extract file ID from URL")
        return None

    print(f"Downloading file ID: {file_id}")

    try:
        filename = gdown.download(
            id=file_id,
            output=output,
            quiet=False,
        )

        if filename:
            print(f"Downloaded: {filename}")
            return filename
        else:
            print("Error: Download failed")
            return None

    except Exception as e:
        print(f"Error: {e}")
        return None


def main():
    import argparse

    parser = argparse.ArgumentParser(description="Download from Google Drive")
    parser.add_argument("url", help="Google Drive sharing URL")
    parser.add_argument("-o", "--output", help="Output filename")

    args = parser.parse_args()

    result = download(args.url, args.output)
    if result:
        print(f"OUTPUT_FILE={result}")
        sys.exit(0)
    else:
        sys.exit(1)


if __name__ == "__main__":
    main()