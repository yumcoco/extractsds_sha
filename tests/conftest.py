import os
from pathlib import Path

import pytest

from sds_extract.step1_read_pdf import Line
from sds_extract.step2_locate import Region

ROOT = Path(__file__).resolve().parent.parent
# The three sample PDFs: data/pdf/ by default, or the folder in SDS_PDF_DIR
PDF_DIR = Path(os.environ.get("SDS_PDF_DIR", ROOT / "data" / "pdf"))
GRIFFON, KROON, BISON = "assSDS-120636860.pdf", "assSDS-123006278.pdf", "assSDS-128374293.pdf"


def pdf(name: str) -> Path:
    path = PDF_DIR / name
    if not path.exists():
        pytest.skip(f"sample PDF not found: {path} (set SDS_PDF_DIR)")
    return path


def region(*texts: str, name: str = "test", hidden: dict[int, str] | None = None) -> Region:
    """A region built from plain lines, for tests that need no PDF."""
    hidden = hidden or {}
    lines = [Line(page=1, text=t, box=(0, 0, 0, 0), order=i, hidden=hidden.get(i, "")) for i, t in enumerate(texts)]
    return Region(name, lines, found=True)
