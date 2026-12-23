"""PDF reading: headings, paragraphs, tables and scanned pages to page-tagged chunks.

Pages are read one at a time and released, so memory depends on the largest
page and not on the length of the document. Chunks never cross a page boundary,
which keeps page references exact.
"""

import gc
import logging
import os
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from app.config import settings
from app.services.document_processor import TextChunk
from app.services.file_processor import FileProcessingError

logger = logging.getLogger(__name__)

CHUNK_SIZE = 1200  # characters; about 300 tokens, so six chunks fit the 4096-token context
CHUNK_OVERLAP = 150
TABULAR_MAX_PAGES = 50  # the SQL table parser holds the whole table in memory
MAX_TABLE_EDGES = 2000  # above this a page is a drawing, and table detection becomes very slow

OCR_DPI = 200
OCR_MAX_SIDE = 2600  # pixels; caps memory on oversized pages
OCR_MIN_CONFIDENCE = 30
TESSDATA_DIR = Path(__file__).resolve().parents[2] / "tessdata"

_BOLD = re.compile(r"bold|black|heavy", re.I)
_LIST_ITEM = re.compile(r"^(?:[•●▪◦*–-]|\(?(?:\d{1,3}|[a-zA-Z]|[ivx]{1,4})[.)])\s")
_NUMBERED_HEADING = re.compile(r"^(?:(?:section|chapter|article|part)\s+\w+|\d+(?:\.\d+)*\.?|[IVX]+\.)\s+[A-Z][^.;]{2,60}$", re.I)


@dataclass
class PdfContent:
    chunks: list[TextChunk]
    page_count: int
    notice: str | None  # what the user should know about pages that were not read well
    is_table: bool  # mostly rows of data, worth loading for SQL as well


# ── Layout: words to headings, paragraphs and rows ───────────────────

def _cluster_rows(words: list[dict]) -> list[list[dict]]:
    """Group words that sit on the same line."""
    rows: list[list[dict]] = []
    for word in sorted(words, key=lambda w: (w["top"] + w["bottom"]) / 2):
        mid = (word["top"] + word["bottom"]) / 2
        if rows:
            first = rows[-1][0]
            if mid - (first["top"] + first["bottom"]) / 2 <= 0.5 * (first["bottom"] - first["top"]):
                rows[-1].append(word)
                continue
        rows.append([word])
    return [sorted(row, key=lambda w: w["x0"]) for row in rows]


def _find_gutter(rows: list[list[dict]]) -> float | None:
    """X position of the gap between two text columns, or None for a single column.

    Both sides must be filled with text. A form or a borderless table also has a
    gap, but reading it column by column would separate labels from values.
    """
    if len(rows) < 8:
        return None
    left_edge = min(r[0]["x0"] for r in rows)
    right_edge = max(w["x1"] for r in rows for w in r)
    width = right_edge - left_edge
    best, best_clear = None, 0.6 * len(rows)
    for step in range(35, 66):
        x = left_edge + width * step / 100
        clear = [r for r in rows if not any(w["x0"] < x + 4 and w["x1"] > x - 4 for w in r)]
        if len(clear) <= best_clear:
            continue
        sides = (
            [[w for w in r if w["x1"] <= x] for r in clear],
            [[w for w in r if w["x0"] >= x] for r in clear],
        )
        filled = True
        for side, side_width in zip(sides, (x - left_edge, right_edge - x)):
            used = [sum(w["x1"] - w["x0"] for w in part) for part in side if part]
            if len(used) < 5 or sum(used) / len(used) < 0.6 * side_width:
                filled = False
        if filled:
            best, best_clear = x, len(clear)
    return best


def _line(words: list[dict]) -> dict:
    """Merge a row of words, marking wide gaps so borderless table cells stay apart."""
    text = words[0]["text"]
    for prev, word in zip(words, words[1:]):
        wide = word["x0"] - prev["x1"] > 2 * max(word["size"], 6)
        text += (" | " if wide else " ") + word["text"]
    return {
        "kind": "line", "text": text,
        "x0": words[0]["x0"], "x1": words[-1]["x1"],
        "top": min(w["top"] for w in words), "bottom": max(w["bottom"] for w in words),
        "size": max(w["size"] for w in words), "bold": all(w["bold"] for w in words),
    }


def _reading_order(words: list[dict], tables: list[dict]) -> list[dict]:
    """Lines and tables in the order a person reads them, including two-column pages."""
    rows = _cluster_rows(words)
    gutter = _find_gutter(rows)
    if gutter is None:
        return sorted([_line(r) for r in rows] + tables, key=lambda i: i["top"])

    items = list(tables)
    for row in rows:
        if any(w["x0"] < gutter < w["x1"] for w in row):
            items.append(_line(row))
        else:
            for part in ([w for w in row if w["x1"] <= gutter], [w for w in row if w["x0"] >= gutter]):
                if part:
                    items.append(_line(part))

    ordered, left, right = [], [], []
    for item in sorted(items, key=lambda i: i["top"]):
        if item["x1"] <= gutter:
            left.append(item)
        elif item["x0"] >= gutter:
            right.append(item)
        else:  # full width: finish both columns above it first
            ordered += left + right + [item]
            left, right = [], []
    return ordered + left + right


def _is_heading(line: dict, body_size: float, scanned: bool) -> bool:
    text = line["text"]
    if len(text) > 120 or " | " in text or not re.search(r"[A-Za-z]{2}", text):
        return False
    if line["size"] >= body_size * (1.5 if scanned else 1.15):
        return True
    if text[-1] in ".,;:":
        return False
    if scanned:  # no font information, so go by wording
        return bool(_NUMBERED_HEADING.match(text)) or (len(text) <= 80 and text.isupper())
    return line["bold"] and len(text) <= 80


def _to_blocks(items: list[dict], body_size: float, scanned: bool) -> list[tuple[str, object]]:
    """Merge lines into ("heading", text), ("text", text) and ("table", rows) blocks."""
    right_edge = max((i["x1"] for i in items), default=0)
    blocks: list[tuple[str, object]] = []
    prev = None
    for item in items:
        if item["kind"] == "table":
            blocks.append(("table", item["rows"]))
            prev = None
            continue
        text = item["text"]
        if _is_heading(item, body_size, scanned):
            blocks.append(("heading", text))
            prev = None
            continue
        gap = item["top"] - prev["bottom"] if prev else 0
        if prev is None or gap > 0.8 * item["size"]:
            blocks.append(("text", text))
        else:
            before = blocks[-1][1]
            keep_line = (
                " | " in text or " | " in prev["text"] or _LIST_ITEM.match(text)
                or (gap >= 0 and prev["x1"] < 0.7 * right_edge)
            )
            if keep_line:
                merged = f"{before}\n{text}"
            elif re.search(r"[a-z]-$", before) and text[0].islower():
                merged = before[:-1] + text
            else:
                merged = f"{before} {text}"
            blocks[-1] = ("text", merged)
        prev = item
    return blocks


# ── Chunking ─────────────────────────────────────────────────────────

def _split_text(text: str) -> list[str]:
    """Split long text at line or sentence ends, with overlap."""
    parts, start = [], 0
    while len(text) - start > CHUNK_SIZE:
        window = text[start:start + CHUNK_SIZE]
        cut = max(window.rfind("\n"), window.rfind(". ") + 1)
        if cut < CHUNK_SIZE // 2:
            cut = window.rfind(" ")
        if cut < CHUNK_SIZE // 2:
            cut = CHUNK_SIZE
        end = start + cut
        parts.append(text[start:end].strip())
        overlap = text.find(" ", end - CHUNK_OVERLAP, end)
        start = overlap + 1 if overlap != -1 else end
    parts.append(text[start:].strip())
    return [p for p in parts if p]


def _split_table(rows: list[list[str]]) -> list[str]:
    """Render rows as text, repeating the header row in every part."""
    lines = ["| " + " | ".join(row) + " |" for row in rows]
    header, parts, current = lines[0], [], lines[0]
    for line in lines[1:]:
        if len(current) + len(line) > CHUNK_SIZE and current != header:
            parts.append(current)
            current = header
        current += "\n" + line
    parts.append(current)
    # A row longer than a chunk still has to fit the model's context
    return [piece for part in parts for piece in (_split_text(part) if len(part) > 2 * CHUNK_SIZE else [part])]


class _Chunker:
    """Collects blocks into chunks, labelling each with the section it belongs to."""

    def __init__(self):
        self.chunks: list[TextChunk] = []
        self.section = ""
        self._parts: list[str] = []
        self._label = ""

    def add_page(self, page_num: int, blocks: list[tuple[str, object]]):
        for kind, value in blocks:
            if kind == "heading":
                if self._size() > CHUNK_SIZE // 4:
                    self._flush(page_num)
                self._append(value, page_num)
                self.section = value
                continue
            for piece in _split_table(value) if kind == "table" else _split_text(value):
                self._append(piece, page_num)
        self._flush(page_num)

    def _size(self) -> int:
        return sum(len(p) for p in self._parts)

    def _append(self, text: str, page_num: int):
        if self._parts and self._size() + len(text) > CHUNK_SIZE:
            self._flush(page_num)
        if not self._parts:
            self._label = self.section
        self._parts.append(text)

    def _flush(self, page_num: int):
        if not self._parts:
            return
        content = "\n\n".join(self._parts)
        if self._label:
            content = f"[Section: {self._label}]\n{content}"
        self.chunks.append(TextChunk(content, page_num, len(self.chunks), 0, len(content)))
        self._parts = []


# ── Reading one page ─────────────────────────────────────────────────

def _page_tables(page) -> list[dict]:
    """Tables drawn with ruling lines."""
    if len(page.edges) > MAX_TABLE_EDGES:
        return []
    tables = []
    for table in page.find_tables():
        rows = [[" ".join((cell or "").split()) for cell in row] for row in table.extract()]
        rows = [row for row in rows if any(row)]
        if len(rows) >= 2 and len(rows[0]) >= 2:
            x0, top, x1, bottom = table.bbox
            first_row = table.rows[0].bbox
            fonts = [c["fontname"] for c in page.chars if first_row[1] <= (c["top"] + c["bottom"]) / 2 <= first_row[3]]
            tables.append({
                "kind": "table", "rows": rows, "x0": x0, "x1": x1, "top": top, "bottom": bottom,
                "columns": sorted({round(cell[0]) for cell in table.cells}),
                "bold_header": bool(fonts) and all(_BOLD.search(f) for f in fonts),
            })
    return tables


def _continues(table: dict, previous: dict | None, words: list[dict]) -> bool:
    """True when a table at the top of a page carries on from the end of the previous page."""
    return (
        previous is not None
        and len(table["columns"]) == len(previous["columns"])
        and all(abs(a - b) <= 3 for a, b in zip(table["columns"], previous["columns"]))
        and len(table["rows"][0]) == len(previous["rows"][0])
        and table["rows"][0] != previous["rows"][0]  # header printed again
        and not table["bold_header"]
        and not any(w["bottom"] < table["top"] for w in words)
    )


def _page_words(page, tables: list[dict]) -> list[dict]:
    words = []
    for w in page.extract_words(extra_attrs=["size", "fontname"], x_tolerance_ratio=0.15):
        x, y = (w["x0"] + w["x1"]) / 2, (w["top"] + w["bottom"]) / 2
        if any(t["x0"] <= x <= t["x1"] and t["top"] <= y <= t["bottom"] for t in tables):
            continue
        w["bold"] = bool(_BOLD.search(w["fontname"]))
        words.append(w)
    return words


def _needs_ocr(page) -> bool:
    """True when the page shows content that its text layer does not contain."""
    text = "".join(c["text"] for c in page.chars)
    if text.count("(cid:") * 6 > len(text) * 0.3:  # font without a character map
        return bool(text)
    letters = len(text.strip())
    if letters >= 100:
        return False
    area = sum(abs((i["x1"] - i["x0"]) * (i["bottom"] - i["top"])) for i in page.images)
    if area > 0.5 * float(page.width) * float(page.height):
        return True  # a scan, perhaps with a small digital stamp or footer
    return letters == 0 and bool(page.images or page.curves)


class _Ocr:
    """Tesseract, loaded on the first scanned page and released with the document."""

    def __init__(self, path: Path):
        self._path = path
        self._pdf = self._api = None

    def words(self, page_index: int) -> tuple[list[dict], float]:
        """Words in page coordinates, and their mean confidence (0 to 100)."""
        if self._api is None:
            # One thread: small hosts have a fraction of a core
            os.environ.setdefault("OMP_THREAD_LIMIT", "1")
            import pypdfium2
            from tesserocr import PyTessBaseAPI

            self._pdf = pypdfium2.PdfDocument(self._path)
            self._api = PyTessBaseAPI(path=str(TESSDATA_DIR), lang="eng")

        page = self._pdf[page_index]
        scale = min(OCR_DPI / 72, OCR_MAX_SIDE / max(page.get_size()))
        bitmap = page.render(scale=scale, grayscale=True)
        try:
            self._api.SetImage(bitmap.to_pil())
            self._api.SetSourceResolution(max(70, int(scale * 72)))
            tsv = self._api.GetTSVText(0)
        finally:
            self._api.Clear()
            bitmap.close()
            page.close()

        words, confidences, line = [], [], None
        for record in tsv.splitlines():
            cols = record.split("\t")
            if len(cols) < 11:
                continue
            left, top, width, height = (int(c) / scale for c in cols[6:10])
            if cols[0] == "4":
                line = (top, top + height)
            elif cols[0] == "5" and len(cols) > 11 and cols[11].strip() and line:
                confidence = float(cols[10])
                confidences.append(confidence)
                if confidence >= OCR_MIN_CONFIDENCE:
                    words.append({
                        "text": cols[11].strip(), "x0": left, "x1": left + width,
                        "top": line[0], "bottom": line[1], "size": line[1] - line[0], "bold": False,
                    })
        return words, sum(confidences) / len(confidences) if confidences else 0.0

    def close(self):
        if self._api is not None:
            self._api.End()
        if self._pdf is not None:
            self._pdf.close()


def _is_prose(line: str) -> bool:
    """A sentence fragment, as opposed to a row of values."""
    words = line.split()
    return len(words) >= 7 and sum(w.isalpha() and w.islower() for w in words) >= 0.5 * len(words)


def _page_list(pages: list[int]) -> str:
    shown = ", ".join(str(p) for p in pages[:10])
    return f"{shown} and {len(pages) - 10} more" if len(pages) > 10 else shown


# ── Entry point ──────────────────────────────────────────────────────

def read_pdf(path: Path) -> PdfContent:
    """Read a PDF from disk into page-tagged chunks. Blocking: run it in a thread."""
    import pdfplumber
    from pdfminer.pdfdocument import PDFPasswordIncorrect

    try:
        pdf = pdfplumber.open(path)
    except Exception as e:
        if isinstance(e, PDFPasswordIncorrect) or any(isinstance(a, PDFPasswordIncorrect) for a in e.args):
            raise FileProcessingError("This PDF is password-protected. Remove the password and upload it again.")
        raise FileProcessingError("This file could not be opened as a PDF. It may be damaged.")

    chunker, ocr = _Chunker(), _Ocr(path)
    sizes = {False: Counter(), True: Counter()}  # line sizes seen so far, digital and scanned
    ocr_pages = lines = prose = 0
    skipped, unclear, failed = [], [], []
    last_table: dict | None = None
    try:
        page_count = len(pdf.pages)
        if page_count > settings.pdf_max_pages:
            raise FileProcessingError(
                f"This PDF has {page_count} pages. The limit is {settings.pdf_max_pages}; split it and upload the parts."
            )
        for number, page in enumerate(pdf.pages, 1):
            try:
                scanned = _needs_ocr(page)
                if scanned:
                    if ocr_pages >= settings.ocr_max_pages:
                        skipped.append(number)
                        continue
                    ocr_pages += 1
                    tables = []
                    words, confidence = ocr.words(number - 1)
                    if confidence < 60:
                        unclear.append(number)
                else:
                    tables = _page_tables(page)
                    words = _page_words(page, tables)

                if tables and _continues(tables[0], last_table, words):
                    tables[0]["rows"].insert(0, last_table["rows"][0])

                for word in words:
                    sizes[scanned][round(word["size"])] += len(word["text"])
                body_size = sizes[scanned].most_common(1)[0][0] if sizes[scanned] else 10
                items = _reading_order(words, tables)
                chunker.add_page(number, _to_blocks(items, body_size, scanned))

                last_table = items[-1] if items and items[-1]["kind"] == "table" else None
                for item in items:
                    count = len(item["rows"]) if item["kind"] == "table" else 1
                    lines += count
                    prose += item["kind"] == "line" and _is_prose(item["text"])
            except Exception as e:
                logger.warning(f"PDF page {number} could not be read: {e}")
                failed.append(number)
            finally:
                page.close()
    finally:
        ocr.close()
        pdf.close()
        gc.collect()

    if not chunker.chunks:
        raise FileProcessingError("No readable text was found in this PDF.")

    notes = []
    if skipped:
        notes.append(f"Only the first {settings.ocr_max_pages} scanned pages were read; not read: {_page_list(skipped)}.")
    if failed:
        notes.append(f"Pages that could not be read: {_page_list(failed)}.")
    if unclear:
        notes.append(f"Scanned pages that were hard to read: {_page_list(unclear)}.")

    return PdfContent(
        chunks=chunker.chunks,
        page_count=page_count,
        notice=" ".join(notes) or None,
        is_table=not ocr_pages and page_count <= TABULAR_MAX_PAGES and lines >= 5 and prose < 0.2 * lines,
    )
