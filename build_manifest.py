#!/usr/bin/env python3
"""
Walks books/*/book.yaml, validates each entry, and compiles them into a
single manifest.json at the repo root — the one file the app actually fetches.

Usage:
    python3 build_manifest.py

Exit code is non-zero if validation fails, so CI can block a broken build.
"""

import os
import sys
import json
import hashlib
import subprocess
import datetime

import yaml

REPO_ROOT = os.path.dirname(os.path.abspath(__file__))
BOOKS_DIR = os.path.join(REPO_ROOT, "books")
MANIFEST_PATH = os.path.join(REPO_ROOT, "manifest.json")

REQUIRED_FIELDS = ["title", "course_number", "tags", "status"]


def folder_checksum(folder_path):
    """sha256 over the sorted contents of every file in the book's folder.
    Multi-file books (chapters, images, css) are covered automatically."""
    sha = hashlib.sha256()
    for root, _, files in os.walk(folder_path):
        for name in sorted(files):
            file_path = os.path.join(root, name)
            with open(file_path, "rb") as f:
                sha.update(f.read())
    return "sha256:" + sha.hexdigest()


def folder_size_kb(folder_path):
    total = 0
    for root, _, files in os.walk(folder_path):
        for name in files:
            total += os.path.getsize(os.path.join(root, name))
    return round(total / 1024, 1)


def git_last_updated(path):
    """Date of the last git commit touching this path, else file mtime."""
    try:
        result = subprocess.run(
            ["git", "log", "-1", "--format=%cd", "--date=short", "--", path],
            cwd=REPO_ROOT, capture_output=True, text=True, timeout=5,
        )
        date = result.stdout.strip()
        if date:
            return date
    except Exception:
        pass
    mtime = os.path.getmtime(path)
    return datetime.date.fromtimestamp(mtime).isoformat()


def main():
    errors = []
    seen_ids = set()
    books = []

    if not os.path.isdir(BOOKS_DIR):
        print(f"ERROR: books directory not found at {BOOKS_DIR}")
        sys.exit(1)

    for course_number in sorted(os.listdir(BOOKS_DIR)):
        folder = os.path.join(BOOKS_DIR, course_number)
        if not os.path.isdir(folder):
            continue

        yaml_path = os.path.join(folder, "book.yaml")
        index_path = os.path.join(folder, "index.html")

        if not os.path.isfile(yaml_path):
            errors.append(f"[{course_number}] missing book.yaml")
            continue
        if not os.path.isfile(index_path):
            errors.append(f"[{course_number}] missing index.html (required entry point)")
            continue

        with open(yaml_path, "r", encoding="utf-8") as f:
            try:
                data = yaml.safe_load(f) or {}
            except yaml.YAMLError as e:
                errors.append(f"[{course_number}] invalid YAML: {e}")
                continue

        missing = [field for field in REQUIRED_FIELDS if field not in data]
        if missing:
            errors.append(f"[{course_number}] missing required field(s): {', '.join(missing)}")
            continue

        if str(data["course_number"]) != course_number:
            errors.append(
                f"[{course_number}] folder name and course_number in book.yaml don't match "
                f"({data['course_number']!r})"
            )
            continue

        book_id = course_number
        if book_id in seen_ids:
            errors.append(f"[{course_number}] duplicate id/course_number")
            continue
        seen_ids.add(book_id)

        books.append({
            "id": book_id,
            "title": data["title"],
            "course_number": str(data["course_number"]),
            "college": data.get("college"),  # None = public
            "tags": data.get("tags", []),
            "status": data["status"],
            "path": f"books/{course_number}/",   # folder only — host resolves index.html
            "size_kb": folder_size_kb(folder),
            "checksum": folder_checksum(folder),
            "last_updated": git_last_updated(folder),
        })

    if errors:
        print("Manifest build failed with the following errors:\n")
        for e in errors:
            print(" -", e)
        sys.exit(1)

    books.sort(key=lambda b: b["course_number"])

    manifest = {
        "version": datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "book_count": len(books),
        "books": books,
    }

    with open(MANIFEST_PATH, "w", encoding="utf-8") as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
        f.write("\n")

    print(f"manifest.json written with {len(books)} book(s) -> {MANIFEST_PATH}")


if __name__ == "__main__":
    main()
