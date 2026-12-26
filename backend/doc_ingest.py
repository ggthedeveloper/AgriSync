from __future__ import annotations

import io
import json
import re
import urllib.request
from pathlib import Path
from typing import Any, Dict, List

from pypdf import PdfReader

try:
    from backend.config import DATA_DIR
except ImportError:
    from config import DATA_DIR

OFFICIAL_PDF_SOURCES = [
    {
        "doc_id": "dppqs_rice_ipm",
        "doc_title": "DPPQS AESA-based IPM Package for Rice",
        "supported_crop": "rice",
        "geographical_coverage": "India (General National IPM Package)",
        "source_url": "https://ppqs.gov.in/sites/default/files/rice.pdf",
    },
    {
        "doc_id": "dppqs_cotton_ipm",
        "doc_title": "DPPQS AESA-based IPM Package for Cotton",
        "supported_crop": "cotton",
        "geographical_coverage": "India (General National IPM Package)",
        "source_url": "https://ppqs.gov.in/sites/default/files/cotton.pdf",
    },
    {
        "doc_id": "dppqs_wheat_ipm",
        "doc_title": "DPPQS AESA-based IPM Package for Wheat",
        "supported_crop": "wheat",
        "geographical_coverage": "India (General National IPM Package)",
        "source_url": "https://ppqs.gov.in/sites/default/files/wheat.pdf",
    },
]


def _extract_pub_year_from_pages(reader: PdfReader) -> str:
    for page in reader.pages[:6]:
        txt = page.extract_text() or ""
        m = re.search(r"(?:©|Citation[^0-9]{0,120})(20\d{2})", txt)
        if m:
            return m.group(1)
    return "unknown"


def ingest_official_pdfs(out_path: Path | None = None) -> List[Dict[str, Any]]:
    chunks: List[Dict[str, Any]] = []
    for src in OFFICIAL_PDF_SOURCES:
        req = urllib.request.Request(src["source_url"], headers={"User-Agent": "Mozilla/5.0 AgriSync/3.0"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read()
            reader = PdfReader(io.BytesIO(raw))
            pub_date = _extract_pub_year_from_pages(reader)
            for idx, page in enumerate(reader.pages, start=1):
                txt = " ".join((page.extract_text() or "").split())
                if len(txt) >= 80:
                    chunks.append({
                        "doc_id": src["doc_id"],
                        "doc_title": src["doc_title"],
                        "page_number": idx,
                        "publication_date": pub_date,
                        "effective_year": "unknown",
                        "supported_crop": src["supported_crop"],
                        "geographical_coverage": src["geographical_coverage"],
                        "source_url": src["source_url"],
                        "text": txt[:2500],
                    })
        except Exception:
            continue
    target = out_path or (DATA_DIR / "doc_chunks.json")
    target.write_text(json.dumps(chunks, indent=2, ensure_ascii=False), encoding="utf-8")
    return chunks


if __name__ == "__main__":
    res = ingest_official_pdfs()
    print(f"Ingested {len(res)} page chunks")
