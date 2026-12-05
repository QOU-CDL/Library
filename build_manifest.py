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

A folder starting with "_" (e.g. "_shared"), AT ANY DEPTH, is internal
storage, not a student-facing section. It is never recursed as part of the
normal hierarchy. Instead, a course shared across multiple
colleges/specialties can live once in a "_"-prefixed folder's
<course_number>/ (full content: book.yaml, cover, index.html), and a tiny
"dummy" book.yaml containing only `ref: "<course_number>"` can be dropped in
any number of real locations (a college root, a specialty folder, etc.).
Each dummy produces its own manifest entry with its own section_path (so
visibility/filtering is correct per location), but its `path` points at the
one real canonical copy, so content is never duplicated or downloaded twice.

Because "_"-prefixed folders are discovered at any depth, you can use
whichever scope fits a given course:
  - books/_shared/0150/              -> a top-level pool, for courses shared
                                         across DIFFERENT colleges
  - books/<college>/_shared/0150/    -> scoped to just that college, for a
                                         course shared only among ITS OWN
                                         specialties (the common case)
A course_number must be unique across every "_"-prefixed folder combined,
wherever they live — a duplicate is a build error, same as everywhere else.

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


def find_shared_folders(dir_path):
    """Recursively find every '_'-prefixed folder, anywhere in the tree
    (books/_shared/, books/<college>/_shared/, etc.). Once inside one, its
    own subfolders are course_number leaves, not more nesting to search."""
    found = []
    for entry in sorted(os.listdir(dir_path)):
        full = os.path.join(dir_path, entry)
        if not os.path.isdir(full) or entry.startswith("."):
            continue
        if entry.startswith("_"):
            found.append(full)
        else:
            found.extend(find_shared_folders(full))
    return found


def load_shared_lookup(errors):
    """Scan every '_'-prefixed folder, at any depth, for full, real book
    content. Returns {course_number: canonical_book_dict}, merged across
    however many such folders exist (top-level, per-college, etc.)."""
    lookup = {}
    for shared_dir in find_shared_folders(REPO_ROOT):
        rel_shared = os.path.relpath(shared_dir, REPO_ROOT).replace(os.sep, "/")

        for course_number in sorted(os.listdir(shared_dir)):
            course_dir = os.path.join(shared_dir, course_number)
            if not os.path.isdir(course_dir):
                continue

            yaml_path = os.path.join(course_dir, "book.yaml")
            index_path = os.path.join(course_dir, "index.html")
            label = f"{rel_shared}/{course_number}"

            if not os.path.isfile(yaml_path):
                errors.append(f"[{label}] missing book.yaml")
                continue
            if not os.path.isfile(index_path):
                errors.append(f"[{label}] missing index.html (required entry point)")
                continue

            with open(yaml_path, "r", encoding="utf-8") as f:
                try:
                    data = yaml.safe_load(f) or {}
                except yaml.YAMLError as e:
                    errors.append(f"[{label}] invalid YAML: {e}")
                    continue

            if "ref" in data:
                errors.append(f"[{label}] canonical shared content can't itself contain `ref`")
                continue

            missing = [field for field in REQUIRED_FIELDS if field not in data]
            if missing:
                errors.append(f"[{label}] missing required field(s): {', '.join(missing)}")
                continue

            cover_path = os.path.join(course_dir, data.get("cover_image", ""))
            if not data.get("cover_image") or not os.path.isfile(cover_path):
                errors.append(f"[{label}] cover_image '{data.get('cover_image')}' not found in folder")
                continue

            if str(data["course_number"]) != course_number:
                errors.append(
                    f"[{label}] folder name and course_number in book.yaml don't match "
                    f"({data['course_number']!r})"
                )
                continue

            if course_number in lookup:
                errors.append(
                    f"[{label}] duplicate shared course_number '{course_number}' — "
                    f"already defined at {lookup[course_number]['canonical_path']}"
                )
                continue

            lookup[course_number] = {
                "title": data["title"],
                "tags": data.get("tags", []),
                "status": data["status"],
                "cover_image": data["cover_image"],
                "canonical_path": f"{rel_shared}/{course_number}/",
                "size_kb": folder_size_kb(course_dir),
                "checksum": folder_checksum(course_dir),
                "last_updated": git_last_updated(course_dir),
            }
    return lookup


def walk(dir_path, section_path, errors, seen_ids, books, shared_lookup):
    for entry in sorted(os.listdir(dir_path)):
        full = os.path.join(dir_path, entry)
        if not os.path.isdir(full) or entry.startswith(".") or entry.startswith("_"):
            # "_"-prefixed folders (e.g. _shared/) are internal storage,
            # already handled separately by load_shared_lookup(). Skip here.
            continue

        yaml_path = os.path.join(full, "book.yaml")
        label = "/".join(section_path + [entry])

        if not os.path.isfile(yaml_path):
            # No book.yaml here -> this is an organizational section folder,
            # not a book. Recurse into it, one level deeper in the hierarchy.
            walk(full, section_path + [entry], errors, seen_ids, books, shared_lookup)
            continue

        # This folder has book.yaml -> it's a book leaf, not a section.
        course_number = entry

        with open(yaml_path, "r", encoding="utf-8") as f:
            try:
                data = yaml.safe_load(f) or {}
            except yaml.YAMLError as e:
                errors.append(f"[{label}] invalid YAML: {e}")
                continue

        book_id = "/".join(section_path + [course_number])
        if book_id in seen_ids:
            errors.append(f"[{label}] duplicate id")
            continue

        # ---- Dummy pointer into _shared/ ----
        if "ref" in data:
            ref = str(data["ref"])
            if ref != course_number:
                errors.append(
                    f"[{label}] dummy folder name must match its ref ({ref!r})"
                )
                continue
            canonical = shared_lookup.get(ref)
            if not canonical:
                errors.append(f"[{label}] ref '{ref}' not found under any _-prefixed folder")
                continue

            seen_ids.add(book_id)
            books.append({
                "id": book_id,
                "title": canonical["title"],
                "course_number": course_number,
                "section_path": section_path,
                "tags": canonical["tags"],
                "status": canonical["status"],
                "path": canonical["canonical_path"],   # content loads from the one real copy
                "cover_image": canonical["cover_image"],
                "size_kb": canonical["size_kb"],
                "checksum": canonical["checksum"],
                "last_updated": canonical["last_updated"],
                "shared_from": canonical["canonical_path"],
            })
            continue

        # ---- Regular, fully self-contained book ----
        index_path = os.path.join(full, "index.html")
        if not os.path.isfile(index_path):
            errors.append(f"[{label}] missing index.html (required entry point)")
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

    shared_lookup = load_shared_lookup(errors)
    walk(REPO_ROOT, [], errors, seen_ids, books, shared_lookup)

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
