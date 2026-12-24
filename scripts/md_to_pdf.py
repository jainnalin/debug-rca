#!/usr/bin/env python3
"""Convert a markdown report to PDF via styled HTML + headless Chrome.

Usage: python3 scripts/md_to_pdf.py <input.md> [-o output.pdf]

Requires Google Chrome (macOS) for the HTML->PDF step. Falls back to
reporting an error if Chrome is not installed.
"""
import html
import re
import subprocess
import sys
from pathlib import Path

CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"

CSS = """
body { font-family: -apple-system, Helvetica, Arial, sans-serif; max-width: 800px;
       margin: 40px auto; padding: 0 24px; color: #1a1a1a; font-size: 13px; line-height: 1.55; }
h1 { font-size: 22px; border-bottom: 2px solid #333; padding-bottom: 6px; }
h2 { font-size: 17px; border-bottom: 1px solid #ccc; padding-bottom: 4px; margin-top: 28px; }
h3 { font-size: 14px; margin-top: 20px; }
table { border-collapse: collapse; width: 100%; margin: 12px 0; font-size: 12px; }
th, td { border: 1px solid #bbb; padding: 5px 8px; text-align: left; vertical-align: top; }
th { background: #f0f0f0; }
code { background: #f4f4f4; padding: 1px 4px; border-radius: 3px; font-size: 12px; }
pre { background: #f6f8fa; padding: 10px; border-radius: 6px; overflow-x: auto; }
pre code { background: none; padding: 0; }
blockquote { border-left: 3px solid #ccc; margin-left: 0; padding-left: 12px; color: #555; }
hr { border: none; border-top: 1px solid #ddd; margin: 20px 0; }
a { color: #0645ad; }
"""


def inline(text: str) -> str:
    text = html.escape(text, quote=False)
    text = re.sub(r"`([^`]+)`", r"<code>\1</code>", text)
    text = re.sub(r"\*\*([^*]+)\*\*", r"<strong>\1</strong>", text)
    text = re.sub(r"(?<!\w)\*([^*\n]+)\*(?!\w)", r"<em>\1</em>", text)
    text = re.sub(r"\[([^\]]+)\]\(([^)]+)\)", r'<a href="\2">\1</a>', text)
    return text


def md_to_html(md: str) -> str:
    lines = md.split("\n")
    out, i = [], 0
    in_list = in_table = in_code = False

    def close_blocks():
        nonlocal in_list, in_table
        if in_list:
            out.append("</ul>")
            in_list = False
        if in_table:
            out.append("</table>")
            in_table = False

    while i < len(lines):
        line = lines[i]

        if line.strip().startswith("```"):
            close_blocks()
            if in_code:
                out.append("</code></pre>")
                in_code = False
            else:
                out.append("<pre><code>")
                in_code = True
            i += 1
            continue
        if in_code:
            out.append(html.escape(line) + "\n")
            i += 1
            continue

        if not line.strip():
            close_blocks()
            i += 1
            continue

        m = re.match(r"^(#{1,4})\s+(.*)", line)
        if m:
            close_blocks()
            level = len(m.group(1))
            out.append(f"<h{level}>{inline(m.group(2))}</h{level}>")
            i += 1
            continue

        if line.strip() == "---":
            close_blocks()
            out.append("<hr>")
            i += 1
            continue

        if line.lstrip().startswith(">"):
            close_blocks()
            out.append(f"<blockquote><p>{inline(line.lstrip()[1:].strip())}</p></blockquote>")
            i += 1
            continue

        if line.strip().startswith("|"):
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            if all(re.fullmatch(r":?-{2,}:?", c) for c in cells):
                i += 1
                continue  # separator row
            if not in_table:
                close_blocks()
                out.append("<table>")
                in_table = True
                tag = "th"
            else:
                tag = "td"
            out.append("<tr>" + "".join(f"<{tag}>{inline(c)}</{tag}>" for c in cells) + "</tr>")
            i += 1
            continue
        elif in_table:
            close_blocks()

        m = re.match(r"^\s*[-*]\s+(.*)", line)
        if m:
            if not in_list:
                close_blocks()
                out.append("<ul>")
                in_list = True
            out.append(f"<li>{inline(m.group(1))}</li>")
            i += 1
            continue
        elif in_list:
            out.append("</ul>")
            in_list = False

        m = re.match(r"^\s*\d+\.\s+(.*)", line)
        if m:
            out.append(f"<p>{inline(m.group(1))}</p>")
            i += 1
            continue

        out.append(f"<p>{inline(line)}</p>")
        i += 1

    close_blocks()
    if in_code:
        out.append("</code></pre>")
    return "\n".join(out)


def main() -> int:
    args = sys.argv[1:]
    if not args:
        print(__doc__)
        return 2
    src = Path(args[0])
    out = Path(args[args.index("-o") + 1]) if "-o" in args else src.with_suffix(".pdf")

    body = md_to_html(src.read_text())
    page = f"<!doctype html><html><head><meta charset='utf-8'><style>{CSS}</style></head><body>{body}</body></html>"

    html_path = src.with_suffix(".html")
    html_path.write_text(page)

    if not Path(CHROME).exists():
        print(f"error: Chrome not found at {CHROME}; wrote {html_path} instead", file=sys.stderr)
        return 1

    subprocess.run(
        [CHROME, "--headless", "--disable-gpu", "--no-pdf-header-footer",
         f"--print-to-pdf={out.resolve()}", html_path.resolve().as_uri()],
        check=True, capture_output=True,
    )
    html_path.unlink(missing_ok=True)
    print(out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
