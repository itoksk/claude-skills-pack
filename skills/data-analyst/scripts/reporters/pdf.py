"""PDF reporter — produce HTML first, then convert to PDF.

Tries WeasyPrint, falls back to playwright/chrome headless if available.
"""
from __future__ import annotations

import shutil
import subprocess
import tempfile
from pathlib import Path

import sys
sys.path.insert(0, str(Path(__file__).parent.parent))

from reporters import html as html_reporter  # noqa: E402
from common.schema import AnalysisResult, MultiAnalysisResult  # noqa: E402


def _try_weasyprint(html_path: Path, pdf_path: Path) -> bool:
    try:
        from weasyprint import HTML
    except ImportError:
        return False
    try:
        HTML(filename=str(html_path)).write_pdf(str(pdf_path))
        return True
    except Exception as exc:
        print(f"[pdf] WeasyPrint failed: {exc}")
        return False


def _try_chrome_headless(html_path: Path, pdf_path: Path) -> bool:
    chrome = shutil.which("google-chrome") or shutil.which("chromium") \
              or shutil.which("chrome") or shutil.which("Google Chrome")
    if not chrome:
        # Try macOS Chrome path
        mac_chrome = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
        if Path(mac_chrome).exists():
            chrome = mac_chrome
    if not chrome:
        return False

    try:
        subprocess.run(
            [chrome, "--headless", "--disable-gpu", "--no-sandbox",
              f"--print-to-pdf={pdf_path}", f"file://{html_path.absolute()}"],
            check=True, capture_output=True, timeout=60,
        )
        return pdf_path.exists()
    except Exception as exc:
        print(f"[pdf] Chrome headless failed: {exc}")
        return False


def write(payload: AnalysisResult | MultiAnalysisResult, output_path: Path) -> Path:
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmpdir:
        html_path = Path(tmpdir) / "report.html"
        html_reporter.write(payload, html_path)

        if _try_weasyprint(html_path, output_path):
            print("[pdf] Generated via WeasyPrint")
            return output_path
        if _try_chrome_headless(html_path, output_path):
            print("[pdf] Generated via Chrome headless")
            return output_path

        # Fallback: copy the HTML next to the requested PDF path so output is not lost
        fallback = output_path.with_suffix(".html")
        shutil.copy(html_path, fallback)
        print(f"[pdf] No PDF engine available. HTML saved to: {fallback}")
        print("[pdf] Install WeasyPrint (`pip install weasyprint`) or Chrome to enable PDF output.")
        return fallback
