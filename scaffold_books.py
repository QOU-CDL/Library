#!/usr/bin/env python3
"""
Scaffolds the folder structure for each course book:
books/<course_number>/
    book.yaml        -> metadata (edit this per book later)
    index.html        -> placeholder homepage (replace with real book content later)
    assets/           -> empty folder for images/css/js specific to this book
        .gitkeep

Run: python3 scaffold_books.py
"""

import os

BOOKS = [
    {
        "number": "0101",
        "name": "تعلّم كيف تتعلّم",
        "tags": ["عام", "متطلب جامعة", "تعلم", "مهارات دراسية", "تطوير ذاتي"],
    },
    {
        "number": "0102",
        "name": "مبادئ الحاسوب",
        "tags": ["عام", "متطلب جامعة", "حاسوب", "تكنولوجيا المعلومات", "برمجة"],
    },
    {
        "number": "0104",
        "name": "تاريخ القدس",
        "tags": ["عام", "متطلب جامعة", "تاريخ", "القدس", "تراث"],
    },
    {
        "number": "0111",
        "name": "اللغة العربية (1)",
        "tags": ["عام", "متطلب جامعة", "لغة عربية", "نحو", "مهارات لغوية"],
    },
    {
        "number": "0205",
        "name": "فلسطين والقضية الفلسطينية",
        "tags": ["عام", "متطلب جامعة", "فلسطين", "القضية الفلسطينية", "تاريخ"],
    },
    {
        "number": "0206",
        "name": "الثقافة الإسلامية",
        "tags": ["عام", "متطلب جامعة", "ثقافة إسلامية", "دين", "فقه"],
    },
]

BASE_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "books")

INDEX_TEMPLATE = """<!DOCTYPE html>
<html lang="ar" dir="rtl">
<head>
<meta charset="UTF-8">
<meta name="viewport" content="width=device-width, initial-scale=1, viewport-fit=cover">
<title>{course_number} - {course_name}</title>
<style>
  :root {{
    --bg: #f7f5f2;
    --card-bg: #ffffff;
    --text: #1f2430;
    --muted: #6b7280;
    --accent: #8a6d3b;
    --border: #e5e0d8;
  }}
  @media (prefers-color-scheme: dark) {{
    :root:not([data-theme="light"]) {{
      --bg: #15171c;
      --card-bg: #1e212a;
      --text: #ecebe8;
      --muted: #9aa0ab;
      --accent: #c9a876;
      --border: #2c3038;
    }}
  }}
  * {{ box-sizing: border-box; }}
  html, body {{
    height: 100%;
    margin: 0;
  }}
  body {{
    background: var(--bg);
    color: var(--text);
    font-family: "Tahoma", "Segoe UI", system-ui, sans-serif;
    display: flex;
    align-items: center;
    justify-content: center;
    padding: 24px;
    padding-top: calc(24px + env(safe-area-inset-top, 0px));
    padding-bottom: calc(24px + env(safe-area-inset-bottom, 0px));
  }}
  .card {{
    background: var(--card-bg);
    border: 1px solid var(--border);
    border-radius: 16px;
    max-width: 480px;
    width: 100%;
    padding: 40px 28px;
    text-align: center;
    box-shadow: 0 2px 10px rgba(0,0,0,0.05);
  }}
  .course-number {{
    display: inline-block;
    font-size: 14px;
    color: var(--muted);
    letter-spacing: 1px;
    border: 1px solid var(--border);
    border-radius: 999px;
    padding: 4px 14px;
    margin-bottom: 18px;
  }}
  h1 {{
    font-size: 26px;
    margin: 0 0 10px;
    line-height: 1.5;
  }}
  p.placeholder-note {{
    color: var(--muted);
    font-size: 13px;
    margin-top: 28px;
    border-top: 1px dashed var(--border);
    padding-top: 16px;
  }}
  .accent-bar {{
    width: 48px;
    height: 4px;
    background: var(--accent);
    border-radius: 2px;
    margin: 0 auto 20px;
  }}
</style>
</head>
<body>
  <div class="card">
    <div class="course-number">مادة {course_number}</div>
    <div class="accent-bar"></div>
    <h1>{course_name}</h1>
    <p class="placeholder-note">هذه صفحة مبدئية (placeholder) — سيتم استبدالها بمحتوى الكتاب الفعلي لاحقاً.</p>
  </div>
</body>
</html>
"""

BOOK_YAML_TEMPLATE = """# Metadata for course {course_number}
title: "{course_name}"
course_number: "{course_number}"
college: null        # null = public / not restricted to a specific college
tags: [{tags}]
status: placeholder   # change to "ready" once real content is added
"""

def main():
    for book in BOOKS:
        folder = os.path.join(BASE_DIR, book["number"])
        os.makedirs(folder, exist_ok=True)

        with open(os.path.join(folder, "index.html"), "w", encoding="utf-8") as f:
            f.write(INDEX_TEMPLATE.format(course_number=book["number"], course_name=book["name"]))

        tags_str = ", ".join(book["tags"])
        with open(os.path.join(folder, "book.yaml"), "w", encoding="utf-8") as f:
            f.write(BOOK_YAML_TEMPLATE.format(
                course_number=book["number"],
                course_name=book["name"],
                tags=tags_str,
            ))

        print(f"Created: books/{book['number']}/  ({book['name']})")

if __name__ == "__main__":
    main()
