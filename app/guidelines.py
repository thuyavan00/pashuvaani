"""The 12 official guideline PDFs (guidelines/): searched on this computer, cited to the doctor.

Retrieval is local keyword search (BM25) over page-sized passages, so it costs no Gemini requests: the AI only
sees the best few passages inside the request it already makes. Each passage the AI says it used becomes a
citation on the case: which PDF, which page, a short quote, and a link that opens the PDF at that page.

The index is built from the PDFs once (about 15 seconds) and kept in data/guidelines_index.json; it is built
again when a PDF is added or changed.
"""

from __future__ import annotations

import json
import logging
import math
import re
import threading
from collections import Counter
from pathlib import Path
from typing import Any

from . import config

log = logging.getLogger(__name__)

DIR = config.BASE_DIR / "guidelines"
INDEX_PATH = config.DATA_DIR / "guidelines_index.json"
CHUNK_WORDS, OVERLAP = 160, 40

# file -> (short title for the doctor, publisher, public link to the original PDF)
DOCS: dict[str, tuple[str, str, str]] = {
    "NDDB_Ethnoveterinary_Medicine_Brochure.pdf": (
        "Ethnoveterinary Medicine", "NDDB", "https://www.nddb.coop/sites/default/files/pdfs/EVM_Brochure_Eng.pdf"),
    "NDDB_Handbook_Good_Dairy_Husbandry_Practices.pdf": (
        "Handbook of Good Dairy Husbandry Practices", "NDDB",
        "https://www.nddb.coop/sites/default/files/handbook_of_good_dairy_husbandry_practices_low.pdf"),
    "NDDB_Manual_on_Cow_Comfort.pdf": (
        "Manual on Cow Comfort", "NDDB", "https://www.nddb.coop/sites/default/files/Manual-on-cow-comfort-low-Eng.pdf"),
    "NDDB-DKP_NADCP_FMD_Brucellosis_Operational_Guidelines.pdf": (
        "NADCP Operational Guidelines (FMD, Brucellosis)", "DAHD via NDDB",
        "https://www.dairyknowledge.in/sites/default/files/pdfs/Operational_Guidelines_NADCP.pdf"),
    "NDDB-DKP_Key_Role_of_Farmers_in_FMD_Control.pdf": (
        "Key Role of Farmers in FMD Control", "NDDB",
        "https://www.dairyknowledge.in/dkp/sites/default/files/key_role_of_animal_farmers.pdf"),
    "FAO_Small_Scale_Dairy_Manual_Vol5_Health_First_Aid.pdf": (
        "Small-Scale Dairy Farming Manual Vol 5: Health and First Aid", "FAO",
        "https://www.fao.org/docrep/pdf/011/t1265e/t1285e.pdf"),
    "FAO_Small_Scale_Dairy_Manual_Vol4.pdf": (
        "Small-Scale Dairy Farming Manual Vol 4: Calving and Calves", "FAO",
        "https://www.fao.org/docrep/pdf/011/t1265e/t1280e.pdf"),
    "FAO_Small_Scale_Dairy_Manual_Vol3.pdf": (
        "Small-Scale Dairy Farming Manual Vol 3: Feeding", "FAO", "https://www.fao.org/docrep/pdf/011/t1265e/t1275e.pdf"),
    "FAO_Lumpy_Skin_Disease_Field_Manual.pdf": (
        "Lumpy Skin Disease Field Manual", "FAO",
        "https://openknowledge.fao.org/server/api/core/bitstreams/1c277d5a-b2eb-42f3-a32a-9c71fde089f0/content"),
    "WOAH_Lumpy_Skin_Disease_Farmer_Poster.pdf": (
        "Lumpy Skin Disease: farmer poster", "WOAH", "https://rr-asia.woah.org/wp-content/uploads/2021/05/oie-poster-farmer-web.pdf"),
    "ICRISAT_Scientific_Dairy_Farming_Practices.pdf": (
        "Scientific Dairy Farming Practices", "ICRISAT", "https://oar.icrisat.org/11179/1/Final%20Dairy%20Farming%20Practices.pdf"),
    "CBSE-NDRI_Management_of_Dairy_Animals.pdf": (
        "Management of Dairy Animals", "CBSE with ICAR-NDRI",
        "https://www.cbse.gov.in/publications/vocational/Dairy%20Science%20and%20Technology/"
        "Magmnt.of%20Dairy%20Animals%20-Dairy%20Husbandry%20XII%20Theory.pdf"),
}

STOP = set("""a an and are as at be been but by can could do does for from had has have he her his how i if in into is it
its may more most must no not of on or our she should so some such than that the their them then there these they this
those to under up very was we were what when where which while who will with would you your also other any each about
after before over only out same use used using all one two three been being per its""".split())


def tokens(text: str) -> list[str]:
    out = []
    for w in re.findall(r"[a-z]+", text.lower()):
        if len(w) < 3 or w in STOP:
            continue
        if w.endswith("ies") and len(w) > 4:
            w = w[:-3] + "y"
        elif w.endswith("es") and len(w) > 4 and w[-3] in "sxz":
            w = w[:-2]
        elif w.endswith("s") and not w.endswith("ss") and len(w) > 3:
            w = w[:-1]
        out.append(w)
    return out


# ------------------------------------------------------------------ index

_lock = threading.Lock()
_index: dict[str, Any] | None = None


def _signature() -> list[list[Any]]:
    return [[p.name, p.stat().st_size, int(p.stat().st_mtime)] for p in sorted(DIR.glob("*.pdf"))]


def build() -> list[dict[str, Any]]:
    """Every PDF page, cut into overlapping passages of about CHUNK_WORDS words."""
    from pypdf import PdfReader
    chunks: list[dict[str, Any]] = []
    for pdf in sorted(DIR.glob("*.pdf")):
        try:
            pages = PdfReader(pdf).pages
        except Exception as e:
            log.warning("could not read %s: %s", pdf.name, e)
            continue
        for n, page in enumerate(pages, start=1):
            words = re.sub(r"\s+", " ", page.extract_text() or "").strip().split(" ")
            if len(words) < 25:   # covers, blank pages, picture-only pages
                continue
            for start in range(0, len(words), CHUNK_WORDS - OVERLAP):
                part = words[start:start + CHUNK_WORDS]
                if len(part) < 25 and start:
                    break
                chunks.append({"file": pdf.name, "page": n, "text": " ".join(part)})
    return chunks


def _load() -> dict[str, Any]:
    global _index
    with _lock:
        if _index is not None:
            return _index
        sig = _signature()
        chunks = None
        if INDEX_PATH.exists():
            try:
                saved = json.loads(INDEX_PATH.read_text(encoding="utf-8"))
                if saved.get("signature") == sig:
                    chunks = saved["chunks"]
            except (OSError, ValueError, KeyError):
                pass
        if chunks is None:
            log.info("building the guidelines index from %d PDFs", len(sig))
            chunks = build()
            INDEX_PATH.parent.mkdir(parents=True, exist_ok=True)
            INDEX_PATH.write_text(json.dumps({"signature": sig, "chunks": chunks}, ensure_ascii=False), encoding="utf-8")
        toks = [Counter(tokens(c["text"])) for c in chunks]
        df: Counter[str] = Counter()
        for t in toks:
            df.update(t.keys())
        lengths = [sum(t.values()) for t in toks]
        _index = {"chunks": chunks, "toks": toks, "df": df, "len": lengths,
                  "avg": (sum(lengths) / len(lengths)) if lengths else 1.0}
        log.info("guidelines index: %d passages from %d PDFs", len(chunks), len(sig))
        return _index


def warm_up() -> None:
    """Build or load the index in the background at startup, so the first farmer does not wait."""
    threading.Thread(target=lambda: _safe_load(), daemon=True).start()


def _safe_load() -> None:
    try:
        _load()
    except Exception:
        log.exception("could not build the guidelines index")


def search(query: str, k: int = 4) -> list[dict[str, Any]]:
    """The k best passages for these words (BM25), at most two from the same PDF page."""
    q = set(tokens(query))
    if not q:
        return []
    ix = _load()
    n = len(ix["chunks"])
    k1, b = 1.4, 0.75
    scored = []
    for i, t in enumerate(ix["toks"]):
        s = 0.0
        for w in q:
            f = t.get(w)
            if not f:
                continue
            idf = math.log(1 + (n - ix["df"][w] + 0.5) / (ix["df"][w] + 0.5))
            s += idf * f * (k1 + 1) / (f + k1 * (1 - b + b * ix["len"][i] / ix["avg"]))
        if s > 0:
            scored.append((s, i))
    scored.sort(reverse=True)
    out, per_page = [], Counter()
    for s, i in scored:
        c = ix["chunks"][i]
        key = (c["file"], c["page"])
        if per_page[key] >= 1:
            continue
        per_page[key] += 1
        out.append({**c, "score": round(s, 2)})
        if len(out) == k:
            break
    return out


# ------------------------------------------------------------------ for the AI, and for the doctor

def case_query(case: dict[str, Any] | None, extra: str = "") -> str:
    """English words that describe the case: the species, the likely problem, the symptoms, the read-back."""
    c = case or {}
    sym = c.get("symptoms_en") or []
    if isinstance(sym, str):
        try:
            sym = json.loads(sym)
        except ValueError:
            sym = [sym]
    parts = [c.get("species") or "", c.get("condition_en") or "", " ".join(sym), c.get("facts_en") or "", extra]
    return " ".join(p for p in parts if p).strip()


def excerpts(query: str, k: int = 4) -> list[dict[str, Any]]:
    """Passages for the AI, labelled G1, G2, ... so it can say which ones it used."""
    try:
        found = search(query, k) if query else []
    except Exception:
        log.exception("guideline search failed")
        return []
    return [{"ref": f"G{i}", "file": c["file"], "page": c["page"], "text": c["text"],
             "source": f"{title(c['file'])} ({DOCS.get(c['file'], ('', '?', ''))[1]}), PDF page {c['page']}"}
            for i, c in enumerate(found, start=1)]


def title(file: str) -> str:
    return DOCS.get(file, (Path(file).stem.replace("_", " "), "", ""))[0]


def link(file: str, page: int) -> str:
    """The original PDF online, opened at that page (works on a doctor's phone)."""
    url = DOCS.get(file, ("", "", ""))[2]
    return f"{url}#page={page}" if url else ""


def best_sentence(text: str, query: str, max_words: int = 32) -> str:
    """The sentence of the passage that shares most words with the case: the quote the doctor sees."""
    q = set(tokens(query))
    sentences = [s.strip() for s in re.split(r"(?<=[.!?;])\s+", text) if len(s.split()) >= 5] or [text]
    best = max(sentences, key=lambda s: len(q & set(tokens(s))))
    words = best.split()
    return " ".join(words[:max_words]) + (" …" if len(words) > max_words else "")


def cite(refs: list[str], given: list[dict[str, Any]], query: str, used: bool = True) -> list[dict[str, Any]]:
    """Citations for the refs the AI named. A ref that was not given to it is dropped, never invented."""
    by_ref = {e["ref"]: e for e in given}
    out, seen = [], set()
    for r in refs:
        e = by_ref.get(str(r).strip().upper())
        if not e or (e["file"], e["page"]) in seen:
            continue
        seen.add((e["file"], e["page"]))
        out.append({"file": e["file"], "title": title(e["file"]), "publisher": DOCS.get(e["file"], ("", "", ""))[1],
                    "page": e["page"], "quote": best_sentence(e["text"], query), "url": link(e["file"], e["page"]),
                    "used": used})
    return out


def related(case: dict[str, Any] | None, k: int = 2) -> list[dict[str, Any]]:
    """No AI advice (an emergency, or the AI is down): the best matching pages, marked as related only."""
    q = case_query(case)
    given = excerpts(q, k)
    return cite([e["ref"] for e in given], given, q, used=False)
