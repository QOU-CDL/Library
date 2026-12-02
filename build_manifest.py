#!/usr/bin/env python3
"""
Recursively walks the repo root and compiles every book.yaml into a single
manifest.json.

A folder is one of two things:
  - a BOOK (it directly contains book.yaml + index.html) -> a leaf
  - a SECTION (an organizational folder with no book.yaml of its own) -> recurse into it

A book's "section_path" is simply the chain of section folder names above it,
e.g. books/technology-applied-science/technology-applied-science-sp1/0301/
  -> section_path: ["technology-applied-science", "technology-applied-science-sp1"]

The special top-level folder "public" means "visible to every student" and is
not part of the student's selected college/specialty chain.

There is no separate `college`/`section` field to keep in sync inside
book.yaml — a book's place in the hierarchy is 100% determined by where it
physically lives, the same way course_number is already cross-checked
against its own folder name. One less thing that can drift out of sync.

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
MANIFEST_PATH = os.path.join(REPO_ROOT, "manifest.json")

REQUIRED_FIELDS = ["title", "course_number", "tags", "status", "cover_image"]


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


def walk(dir_path, section_path, errors, seen_ids, books):
    for entry in sorted(os.listdir(dir_path)):
        full = os.path.join(dir_path, entry)
        if not os.path.isdir(full) or entry.startswith("."):
            continue

        yaml_path = os.path.join(full, "book.yaml")
        index_path = os.path.join(full, "index.html")
        label = "/".join(section_path + [entry])

        if not os.path.isfile(yaml_path):
            # No book.yaml here -> this is an organizational section folder,
            # not a book. Recurse into it, one level deeper in the hierarchy.
            walk(full, section_path + [entry], errors, seen_ids, books)
            continue

        # This folder has book.yaml -> it's a book leaf, not a section.
        course_number = entry

        if not os.path.isfile(index_path):
            errors.append(f"[{label}] missing index.html (required entry point)")
            continue

        with open(yaml_path, "r", encoding="utf-8") as f:
            try:
                data = yaml.safe_load(f) or {}
            except yaml.YAMLError as e:
                errors.append(f"[{label}] invalid YAML: {e}")
                continue

        missing = [field for field in REQUIRED_FIELDS if field not in data]
        if missing:
            errors.append(f"[{label}] missing required field(s): {', '.join(missing)}")
            continue

        cover_path = os.path.join(full, data.get("cover_image", ""))
        if not data.get("cover_image") or not os.path.isfile(cover_path):
            errors.append(f"[{label}] cover_image '{data.get('cover_image')}' not found in folder")
            continue

        if str(data["course_number"]) != course_number:
            errors.append(
                f"[{label}] folder name and course_number in book.yaml don't match "
                f"({data['course_number']!r})"
            )
            continue

        book_id = "/".join(section_path + [course_number])
        if book_id in seen_ids:
            errors.append(f"[{label}] duplicate id")
            continue
        seen_ids.add(book_id)

        books.append({
            "id": book_id,
            "title": data["title"],
            "course_number": str(data["course_number"]),
            "section_path": section_path,  # e.g. ["public"] or ["engineering", "civil"]
            "tags": data.get("tags", []),
            "status": data["status"],
            "path": "/".join(section_path + [course_number]) + "/",  # relative to repo root
            "cover_image": data["cover_image"],  # relative to `path` above
            "size_kb": folder_size_kb(full),
            "checksum": folder_checksum(full),
            "last_updated": git_last_updated(full),
        })


def main():
    errors = []
    seen_ids = set()
    books = []

    walk(REPO_ROOT, [], errors, seen_ids, books)

    if errors:
        print("Manifest build failed with the following errors:\n")
        for e in errors:
            print(" -", e)
        sys.exit(1)

    books.sort(key=lambda b: b["id"])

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
