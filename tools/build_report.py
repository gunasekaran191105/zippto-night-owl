"""Render report/report.md to report/Zippto_Night_Owl_Report.pdf (weasyprint)."""
from pathlib import Path
import markdown
from weasyprint import HTML

root = Path(__file__).resolve().parents[1] / "report"
body = markdown.markdown((root / "report.md").read_text(), extensions=["tables", "md_in_html"])
css = """
@page { size: A4; margin: 14mm 13mm; @bottom-right { content: counter(page); font-size: 8pt; color: #888; } }
body { font-family: 'DejaVu Sans', sans-serif; font-size: 8.6pt; line-height: 1.42; color: #191919; }
h1 { font-size: 17pt; margin: 0 0 4pt; color: #1d2b6b; }
h2 { font-size: 12pt; color: #1d2b6b; border-bottom: 1.5px solid #257de0; padding-bottom: 2pt; margin-top: 16pt; }
table { border-collapse: collapse; width: 100%; margin: 6pt 0 8pt; font-size: 7.8pt; }
th { background: #eef3fb; text-align: left; }
th, td { border-bottom: 1px solid #dde3ec; padding: 2.5pt 4pt; vertical-align: top; }
img { width: 100%; margin: 4pt 0; }
.memo { border: 1.5px solid #257de0; border-radius: 6px; padding: 2pt 10pt 4pt; background: #f8fbff; page-break-after: always; }
.memo h2 { margin-top: 6pt; }
.todo { background: #fff4e5; border-left: 4px solid #f2a600; padding: 6pt; }
code { font-size: 7.6pt; background: #f2f2f2; padding: 0 2px; }
"""
html = f"<html><head><meta charset='utf-8'><style>{css}</style></head><body>{body}</body></html>"
HTML(string=html, base_url=str(root)).write_pdf(root / "Zippto_Night_Owl_Report.pdf")
print("wrote", root / "Zippto_Night_Owl_Report.pdf")
