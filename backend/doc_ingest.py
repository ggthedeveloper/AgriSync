from __future__ import annotations

import io
import json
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
        "publication_date": "2014-01-01",
        "effective_year": "DPPQS IPM Package",
        "source_url": "https://ppqs.gov.in/sites/default/files/rice.pdf",
    },
    {
        "doc_id": "dppqs_cotton_ipm",
        "doc_title": "DPPQS AESA-based IPM Package for Cotton",
        "publication_date": "2014-01-01",
        "effective_year": "DPPQS IPM Package",
        "source_url": "https://ppqs.gov.in/sites/default/files/cotton.pdf",
    },
    {
        "doc_id": "dppqs_wheat_ipm",
        "doc_title": "DPPQS AESA-based IPM Package for Wheat",
        "publication_date": "2014-01-01",
        "effective_year": "DPPQS IPM Package",
        "source_url": "https://ppqs.gov.in/sites/default/files/wheat.pdf",
    },
]


def ingest_official_pdfs(out_path: Path | None = None) -> List[Dict[str, Any]]:
    chunks: List[Dict[str, Any]] = []
    for src in OFFICIAL_PDF_SOURCES:
        req = urllib.request.Request(src["source_url"], headers={"User-Agent": "AgriSync/3.0"})
        try:
            with urllib.request.urlopen(req, timeout=20) as resp:
                raw = resp.read()
            reader = PdfReader(io.BytesIO(raw))
            for idx, page in enumerate(reader.pages, start=1):
                txt = " ".join((page.extract_text() or "").split())
                if len(txt) >= 80:
                    chunks.append({
                        "doc_id": src["doc_id"],
                        "doc_title": src["doc_title"],
                        "page_number": idx,
                        "publication_date": src["publication_date"],
                        "effective_year": src["effective_year"],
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
