"""
virtual_library_backend.py

- Uses Google Custom Search API (preferred) to find PDF links (filetype:pdf).
- If no API key/CX present in config.json, falls back to a simple Google scraping attempt (fragile).
- Also keeps OpenLibrary + Internet Archive helpers and a Drive->direct converter.
- Exposes:
    - search_openlibrary(query)
    - search_internet_archive(query)
    - google_search_pdfs(query)  # pref API, fallback scraping
    - get_ia_download_links(identifier)
    - drive_view_to_direct(drive_url)
    - download_file(url, out_path, progress_callback=None)
    - save_book_record(record)
"""

import os
import json
import re
import requests
from urllib.parse import quote_plus


# Path for the library folder
LIBRARY_FOLDER = r"E:\Virtual_Library\library"
os.makedirs(LIBRARY_FOLDER, exist_ok=True)


# Config path (optional)
import os

CONFIG_PATH = r"E:\config_example.json"


# API endpoints
OPENLIBRARY_SEARCH = "https://openlibrary.org/search.json"
IA_SEARCH = "https://archive.org/advancedsearch.php"
IA_METADATA = "https://archive.org/metadata/{}"
GOOGLE_CSE_URL = "https://www.googleapis.com/customsearch/v1"

# Outputs
BOOKS_FOLDER = r"E:\Virtual_Library\Library"
os.makedirs(BOOKS_FOLDER, exist_ok=True)


# Always store book records in E:\Virtual_Library
BOOKS_DB = r"E:\Virtual_Library\books.json"
if not os.path.exists(BOOKS_DB):
    with open(BOOKS_DB, "w", encoding="utf-8") as f:
        json.dump([], f)


def load_config():
    """Load config file with API keys, or return empty dict if missing."""
    try:
        if os.path.exists(CONFIG_PATH):
            with open(CONFIG_PATH, "r", encoding="utf-8") as f:
                return json.load(f)
        else:
            print(f"Config file not found at {CONFIG_PATH}. Running without API keys.")
            return {}
    except Exception as e:
        print(f"Error loading config: {e}")
        return {}


CONFIG = load_config()


def save_book_record(record):
    try:
        data = []
        if os.path.exists(BOOKS_DB):
            with open(BOOKS_DB, "r", encoding="utf-8") as f:
                data = json.load(f)
        data.append(record)
        with open(BOOKS_DB, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2, ensure_ascii=False)
    except Exception as e:
        print("Error saving book record:", e)


# ---------------- OpenLibrary ----------------
def search_openlibrary(query, limit=10):
    params = {"q": query, "limit": limit}
    try:
        r = requests.get(OPENLIBRARY_SEARCH, params=params, timeout=10)
        r.raise_for_status()
        docs = r.json().get("docs", [])
        out = []
        for d in docs:
            title = d.get("title") or "Unknown"
            authors = d.get("author_name") or []
            olid = None
            if d.get("edition_key"):
                olid = d["edition_key"][0]
            elif d.get("cover_edition_key"):
                olid = d.get("cover_edition_key")
            cover_url = f"https://covers.openlibrary.org/b/olid/{olid}-M.jpg" if olid else None
            out.append({
                "title": title,
                "author": ", ".join(authors) if authors else "Unknown",
                "cover_url": cover_url,
                "olid": olid
            })
        return out
    except Exception as e:
        print("OpenLibrary search failed:", e)
        return []


# ---------------- Internet Archive ----------------
def search_internet_archive(title, rows=6):
    params = {
        "q": f'title:("{title}") AND mediatype:(texts)',
        "fl": "identifier,title,creator",
        "rows": rows,
        "output": "json"
    }
    try:
        r = requests.get(IA_SEARCH, params=params, timeout=10)
        r.raise_for_status()
        docs = r.json().get("response", {}).get("docs", [])
        out = []
        for d in docs:
            out.append({
                "identifier": d.get("identifier"),
                "title": d.get("title"),
                "creator": d.get("creator")
            })
        return out
    except Exception as e:
        print("Internet Archive search failed:", e)
        return []


def get_ia_download_links(identifier):
    try:
        r = requests.get(IA_METADATA.format(identifier), timeout=10)
        r.raise_for_status()
        md = r.json()
        files = md.get("files", []) or []
        out = []
        for f in files:
            name = f.get("name")
            fmt = f.get("format")
            url = f"https://archive.org/download/{identifier}/{name}" if name else None
            if url:
                out.append({"name": name, "format": fmt, "url": url})
        return out
    except Exception as e:
        print("IA metadata failed:", e)
        return []


# ---------------- Google Custom Search (preferred) + scraping fallback ----------------
def google_search_via_api(query, key, cx, num=10):
    """Return list of pdf URLs (direct links) using Google Custom Search JSON API."""
    results = []
    try:
        params = {
            "key": key,
            "cx": cx,
            "q": f"filetype:pdf {query}",
            "num": min(num, 10)
        }
        r = requests.get(GOOGLE_CSE_URL, params=params, timeout=10)
        r.raise_for_status()
        data = r.json()
        for item in data.get("items", []):
            link = item.get("link")
            if link and link.lower().endswith(".pdf"):
                results.append(link)
            else:
                # sometimes link is to a page that has a PDF; include it
                if link:
                    results.append(link)
        return results
    except Exception as e:
        print("Google CSE API call failed:", e)
        return []


def google_search_scrape_simple(query, num=10):
    """
    Fragile fallback: make a simple google.com search and extract .pdf URLs.
    This can be blocked by Google (CAPTCHAs) and is not reliable.
    """
    results = []
    try:
        q = quote_plus(f"filetype:pdf {query}")
        url = f"https://www.google.com/search?q={q}&num={num}"
        headers = {
            "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"
        }
        r = requests.get(url, headers=headers, timeout=10)
        r.raise_for_status()
        text = r.text

        # crude PDF link extraction
        # find http...pdf or https...pdf
        pdfs = re.findall(r"https?://[^\"]+?\.pdf", text, flags=re.IGNORECASE)
        # unique preserve order
        seen = set()
        for p in pdfs:
            if p not in seen:
                seen.add(p)
                results.append(p)
        return results
    except Exception as e:
        print("Google scraping fallback failed:", e)
        return []


def google_search_pdfs(query, max_results=10):
    """Top-level: prefer API if keys present in config, else fallback to scraping attempt."""
    conf = CONFIG or {}
    api_key = conf.get("google_api_key")
    cx = conf.get("google_cx")
    if api_key and cx:
        res = google_search_via_api(query, api_key, cx, num=max_results)
        if res:
            return res
        # if API returns nothing, still attempt a light scrape
    # fallback
    return google_search_scrape_simple(query, num=max_results)


# ---------------- Google Drive URL converter ----------------
def drive_view_to_direct(drive_url):
    try:
        if "drive.google.com" not in drive_url:
            return None
        # handle /file/d/ID/view
        m = re.search(r"/file/d/([a-zA-Z0-9_-]+)", drive_url)
        if m:
            fid = m.group(1)
            return f"https://drive.google.com/uc?export=download&id={fid}"
        # handle open?id=ID
        m = re.search(r"id=([a-zA-Z0-9_-]+)", drive_url)
        if m:
            fid = m.group(1)
            return f"https://drive.google.com/uc?export=download&id={fid}"
        return None
    except Exception:
        return None


# ---------------- Download helper ----------------
def download_file(url, out_path, progress_callback=None, timeout=20):
    """
    Download url -> out_path.
    progress_callback(text) can be provided to receive progress strings.
    Returns (True, out_path) or (False, error_message).
    """
    try:
        with requests.get(url, stream=True, timeout=timeout) as r:
            r.raise_for_status()
            total = int(r.headers.get("content-length", 0) or 0)
            downloaded = 0
            with open(out_path, "wb") as f:
                for chunk in r.iter_content(chunk_size=8192):
                    if chunk:
                        f.write(chunk)
                        downloaded += len(chunk)
                        if total and progress_callback:
                            pct = int(downloaded * 100 / total)
                            progress_callback(f"Downloading... {pct}%")
        return True, out_path
    except Exception as e:
        return False, str(e)

def add_to_library(file_path):
    """Copy the downloaded file to the library folder."""
    import shutil
    try:
        dest_path = os.path.join(LIBRARY_FOLDER, os.path.basename(file_path))
        shutil.copy2(file_path, dest_path)
        return True, dest_path
    except Exception as e:
        return False, str(e)
