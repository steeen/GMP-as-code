"""Builds the PDF versions of the documentation, with the SVG figures embedded.

  docs/overview.pdf     = docs/overview.md + docs/agent-workflow.md
  docs/explanation.pdf  = docs/explanation.md
  docs/explanation-annex11.pdf = docs/explanation-annex11.md
  docs/explanation-annex15.pdf = docs/explanation-annex15.md

Requires: python-markdown and a Chrome/Chromium binary (for printing to PDF).
Usage:    python tools/build_pdfs.py
Not run in CI; run it locally after the overviews are regenerated.
"""
import re
import shutil
import subprocess
import tempfile
from pathlib import Path

import markdown

ROOT = Path(__file__).resolve().parent.parent
DOCS = ROOT / "docs"

CSS = """
@page { size: A4; margin: 16mm 15mm 16mm 15mm; }
body { font-family: 'DejaVu Sans', Arial, sans-serif; font-size: 10.3pt; line-height: 1.45; color: #111; }
h1 { font-size: 19pt; margin: 0 0 8pt; }
h2 { font-size: 14pt; margin: 18pt 0 6pt; border-bottom: 1px solid #ccc; padding-bottom: 3pt; page-break-after: avoid; }
h3 { font-size: 11.5pt; margin: 12pt 0 4pt; page-break-after: avoid; }
table { border-collapse: collapse; width: 100%; margin: 6pt 0 10pt; font-size: 9.2pt; page-break-inside: avoid; }
th, td { border: 1px solid #bbb; padding: 4pt 6pt; vertical-align: top; text-align: left; }
th { background: #f0f0f0; }
code { font-family: 'DejaVu Sans Mono', monospace; font-size: 8.8pt; background: #f4f4f4; padding: 0 2pt; }
pre { background: #f4f4f4; padding: 7pt; font-size: 8.6pt; page-break-inside: avoid; white-space: pre-wrap; }
pre code { background: none; padding: 0; }
blockquote { border-left: 3px solid #b45309; margin: 8pt 0; padding: 2pt 10pt; color: #444; }
.fig { margin: 8pt 0 10pt; page-break-inside: avoid; }
.fig svg { width: 100%; height: auto; }
.break { page-break-before: always; }
a { color: #1d4ed8; text-decoration: none; }
"""


def inline_svgs(html):
    """Replace <img src="x.svg"> by the SVG itself, so the PDF stays vector and self-contained."""
    def repl(m):
        svg = (DOCS / m.group(1)).read_text(encoding="utf-8")
        svg = re.sub(r'\swidth="\d+"\sheight="\d+"', "", svg, count=1)
        return f'<div class="fig">{svg}</div>'
    html = re.sub(r'<p><img alt="[^"]*" src="([\w\-]+\.svg)" /></p>', repl, html)
    return re.sub(r'<img alt="[^"]*" src="([\w\-]+\.svg)" />', repl, html)


def render(parts, title, out):
    body = '<div class="break"></div>'.join(
        inline_svgs(markdown.markdown((DOCS / p).read_text(encoding="utf-8"), extensions=["tables", "fenced_code", "sane_lists"]))
        for p in parts)
    page = f"<!DOCTYPE html><html lang='en'><head><meta charset='utf-8'><title>{title}</title><style>{CSS}</style></head><body>{body}</body></html>"
    chrome = next((shutil.which(c) for c in ["google-chrome", "chromium", "chromium-browser", "chrome"] if shutil.which(c)), None)
    if not chrome:
        raise SystemExit("No Chrome/Chromium found to print the PDF.")
    with tempfile.TemporaryDirectory() as tmp:
        src = Path(tmp) / "doc.html"
        src.write_text(page, encoding="utf-8")
        subprocess.run([chrome, "--headless=new", "--no-sandbox", "--disable-gpu", "--no-pdf-header-footer",
                        f"--print-to-pdf={out}", src.as_uri()], check=True, capture_output=True)
    print("written:", out.relative_to(ROOT))


if __name__ == "__main__":
    render(["overview.md", "agent-workflow.md"], "GMP as code — overview", DOCS / "overview.pdf")
    render(["explanation.md"], "GMP as code — explanation of branch 1", DOCS / "explanation.pdf")
    render(["explanation-annex11.md"], "GMP as code — explanation of branch 2", DOCS / "explanation-annex11.pdf")
    render(["explanation-annex15.md"], "GMP as code — explanation of branch 3", DOCS / "explanation-annex15.pdf")
