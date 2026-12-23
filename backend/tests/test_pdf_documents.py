"""PDF documents: reading, search, answers, isolation and resource limits.

PDFs are built here so the tests need no fixture files. Model replies are faked;
OCR is real.
"""

import asyncio
import io
import json

import httpx
import pytest
from httpx import ASGITransport, AsyncClient
from PIL import Image, ImageDraw, ImageFont

from app.config import settings
from app.services import dataset_service, ollama_client, pdf_processor, text_search_engine
from app.services.document_qa import is_summary_request, named_documents, search_text
from app.services.file_processor import FileProcessingError
from app.services.pdf_processor import read_pdf
from app.services.query_router import _resolve_citations, _unquoted_figures, build_knowledge_prompt


def make_pdf(pages: list[list[tuple]]) -> bytes:
    """Each page is a list of (x, y_from_top, size, text[, bold]) or ("rule", x0, y0, x1, y1)."""
    objects = [b"<< /Type /Catalog /Pages 2 0 R >>", b"",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>",
               b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica-Bold >>"]
    kids = []
    for page in pages:
        ops = []
        for item in page:
            if item[0] == "rule":
                ops.append(f"{item[1]} {800 - item[2]} m {item[3]} {800 - item[4]} l S")
            else:
                x, y, size, text, *bold = item
                text = text.replace("\\", r"\\").replace("(", r"\(").replace(")", r"\)")
                ops.append(f"BT /{'B' if bold else 'F'} {size} Tf {x} {800 - y} Td ({text}) Tj ET")
        stream = "\n".join(ops).encode("latin-1")
        objects.append(b"<< /Length %d >>\nstream\n%s\nendstream" % (len(stream), stream))
        objects.append(b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 600 800] /Contents %d 0 R "
                       b"/Resources << /Font << /F 3 0 R /B 4 0 R >> >> >>" % len(objects))
        kids.append(b"%d 0 R" % len(objects))
    objects[1] = b"<< /Type /Pages /Kids [%s] /Count %d >>" % (b" ".join(kids), len(kids))
    out, offsets = io.BytesIO(b"%PDF-1.4\n"), []
    out.seek(0, 2)
    for i, obj in enumerate(objects, 1):
        offsets.append(out.tell())
        out.write(b"%d 0 obj\n%s\nendobj\n" % (i, obj))
    xref = out.tell()
    out.write(b"xref\n0 %d\n0000000000 65535 f \n" % (len(objects) + 1))
    out.write(b"".join(b"%010d 00000 n \n" % o for o in offsets))
    out.write(b"trailer << /Size %d /Root 1 0 R >>\nstartxref\n%d\n%%%%EOF" % (len(objects) + 1, xref))
    return out.getvalue()


def table(rows, top, widths=(150, 150, 150)):
    xs = [50]
    for w in widths:
        xs.append(xs[-1] + w)
    items = [("rule", xs[0], top + 20 * i, xs[-1], top + 20 * i) for i in range(len(rows) + 1)]
    items += [("rule", x, top, x, top + 20 * len(rows)) for x in xs]
    return items + [(x + 5, top + 20 * i + 14, 10, cell) for i, row in enumerate(rows) for x, cell in zip(xs, row)]


def paragraph(lines, top, x=50):
    return [(x, top + 13 * i, 10, line) for i, line in enumerate(lines)]


def scan(lines) -> bytes:
    """An image-only PDF, as produced by a scanner."""
    image = Image.new("L", (1240, 1650), 255)
    draw, font = ImageDraw.Draw(image), ImageFont.load_default(size=30)
    for x, y, text in lines:
        draw.text((x, y), text, fill=0, font=font)
    out = io.BytesIO()
    image.save(out, "PDF", resolution=150)
    return out.getvalue()


CONTRACT = make_pdf([
    [(50, 50, 20, "Service Agreement"), (50, 90, 14, "1. Payment Terms"),
     *paragraph(["The client pays each invoice within thirty days of receipt; a late fee of 2.5% applies to",
                 "every month of delay after that. All amounts are stated in euros and exclude value added tax."], 115)],
    [(50, 50, 14, "2. Termination"),
     *paragraph(["Either party may terminate this agreement with ninety days of written notice to the other",
                 "party. Termination does not affect payments that were already due before the notice."], 75)],
    [(50, 50, 14, "3. Service Levels"),
     *table([["Plan", "Response time", "Monthly price"], ["Basic", "24 hours", "400"], ["Premium", "2 hours", "1250"]], 80)],
])


@pytest.fixture
def read(tmp_path):
    def _read(data):
        path = tmp_path / "file.pdf"
        path.write_bytes(data)
        return read_pdf(path)
    return _read


# ── Reading ──────────────────────────────────────────────────────────

def test_headings_paragraphs_and_tables(read):
    pdf = read(CONTRACT)
    assert pdf.page_count == 3 and pdf.notice is None and not pdf.is_table
    by_page = {n: " ".join(c.content for c in pdf.chunks if c.page_num == n) for n in (1, 2, 3)}
    assert "within thirty days of receipt; a late fee of 2.5% applies to every month" in by_page[1]
    assert "2. Termination\n\nEither party may terminate" in by_page[2]
    assert "| Plan | Response time | Monthly price |\n| Basic | 24 hours | 400 |" in by_page[3]
    assert by_page[3].count("Premium") == 1  # table text is not repeated as a paragraph


def test_two_columns_are_read_one_after_the_other(read):
    left = [f"left column sentence number {i} runs here" for i in range(12)]
    right = [f"right column sentence number {i} runs here" for i in range(12)]
    text = read(make_pdf([paragraph(left, 60) + paragraph(right, 60, x=320)])).chunks[0].content
    assert text.index("left column sentence number 11") < text.index("right column sentence number 0")


def test_label_value_form_keeps_rows_together(read):
    form = [i for n in range(12) for i in ((50, 60 + 15 * n, 10, f"Field {n}"), (320, 60 + 15 * n, 10, f"Value {n}"))]
    assert "Field 3 | Value 3" in read(make_pdf([form])).chunks[0].content


def test_table_continued_on_next_page_keeps_its_header(read):
    first = table([["Name", "Role", "City"], ["Asha", "Engineer", "Pune"]], 60)
    second = table([["Ravi", "Designer", "Delhi"], ["Sara", "Analyst", "Goa"]], 40)
    chunk = [c for c in read(make_pdf([first, second])).chunks if c.page_num == 2][0]
    assert "| Name | Role | City |\n| Ravi" in chunk.content


def test_long_section_is_split_and_labelled(read):
    lines = [f"Sentence {i} explains one more detail of the travel policy for staff." for i in range(50)]
    chunks = read(make_pdf([[(50, 30, 16, "Travel Policy"), *paragraph(lines, 60)]])).chunks
    assert len(chunks) > 2
    assert all(c.content.startswith("[Section: Travel Policy]") for c in chunks[1:])
    assert all(len(c.content) < 1.3 * pdf_processor.CHUNK_SIZE for c in chunks)
    assert all(any(f"Sentence {i} " in c.content for c in chunks) for i in range(50))


def test_scanned_page_is_read_with_ocr(read):
    pdf = read(scan([(100, 100, "Invoice Number 48213"), (100, 200, "Item"), (800, 200, "Price"),
                     (100, 250, "Keyboard"), (800, 250, "75.00"), (100, 300, "Monitor"), (800, 300, "310.00")]))
    text = pdf.chunks[0].content
    assert "Invoice Number 48213" in text
    assert "Keyboard | 75.00" in text and "Monitor | 310.00" in text


def test_ocr_and_page_limits(read, monkeypatch):
    monkeypatch.setattr(settings, "ocr_max_pages", 0)
    with pytest.raises(FileProcessingError, match="No readable text"):
        read(scan([(100, 100, "Hello")]))
    monkeypatch.setattr(settings, "pdf_max_pages", 2)
    with pytest.raises(FileProcessingError, match="has 3 pages"):
        read(CONTRACT)


def test_damaged_pdf_gives_a_clear_message(read):
    with pytest.raises(FileProcessingError, match="could not be opened"):
        read(b"%PDF-1.4 not really")


# ── Questions ────────────────────────────────────────────────────────

DOCS = [{"id": "1", "original_filename": "travel_policy.pdf"}, {"id": "2", "original_filename": "sales.pdf"}]


@pytest.mark.parametrize("question,expected", [
    ("Summarize this document", True), ("give me a summary", True), ("What is this PDF about?", True),
    ("summarize travel policy", True), ("summarize the refund rules", False), ("summarize page 3", False),
    ("what does it say about refunds", False), ("overview of sales by month", False),
])
def test_summary_requests(question, expected):
    assert is_summary_request(question, DOCS) is expected


def test_named_documents():
    assert [d["id"] for d in named_documents("what does the travel policy say?", DOCS)] == ["1"]
    assert named_documents("total sales", DOCS) == []  # also an everyday word
    assert [d["id"] for d in named_documents("open the sales pdf", DOCS)] == ["2"]


def test_follow_up_is_searched_with_the_previous_question():
    history = [{"role": "user", "content": "What is the refund period?"}, {"role": "assistant", "content": "30 days"}]
    assert search_text("and for contractors?", history) == "What is the refund period? and for contractors?"
    assert search_text("Who signs invoices?", history) == "Who signs invoices?"


def test_citations_point_to_real_pages_only():
    chunks = [{"dataset_id": "1", "page_num": 4, "content": "a"}, {"dataset_id": "1", "page_num": 9, "content": "b"}]
    text, cited = _resolve_citations("X [Passage 2]. Y [Passage 1, 2]. Z [Passage 7]. W [Passage 1 — Page 4].", chunks, {})
    assert text == "X [Page 9]. Y [Page 4; Page 9]. Z. W [Page 4]."
    assert [c["page_num"] for c in cited] == [9, 4]
    text, cited = _resolve_citations("X [Page 9]. Y [Page 50].", chunks, {})
    assert text == "X [Page 9]. Y." and [c["page_num"] for c in cited] == [9]


def test_invented_figures_are_flagged():
    chunks = [{"content": "Revenue was 1,250 in 2024."}]
    assert _unquoted_figures("Revenue was 1250 in 2024 [Page 77].", "", chunks) == []
    assert _unquoted_figures("Revenue was 1,350.", "", chunks) == ["1,350"]


def test_history_is_bounded():
    history = [{"role": "user", "content": "x" * 5000}] * 10
    messages = build_knowledge_prompt("q", [{"page_num": 1, "content": "c"}], history)
    assert len(messages) == 6 and all(len(m["content"]) <= 400 for m in messages[1:5])


# ── End to end ───────────────────────────────────────────────────────

class FakeOllama:
    """Embeds text by the topics it mentions, and records chat calls."""
    topics = ("terminat", "pay", "price", "zebra")

    def __init__(self):
        self.online, self.chats, self.reply = True, [], "Ninety days [Passage 1]."

    async def post(self, path, payload, timeout):
        if not self.online:
            raise httpx.ConnectError("offline")
        if path == "/api/embed":
            texts = payload["input"] if isinstance(payload["input"], list) else [payload["input"]]
            return {"embeddings": [[float(t in x.lower()) for t in self.topics] + [0.1] for x in texts]}
        self.chats.append(payload)
        return {"message": {"content": self.reply}}


@pytest.fixture
async def app_env(mock_db, tmp_path, monkeypatch):
    from app.main import app

    fake = FakeOllama()
    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    for module in ("text_search_engine", "query_router", "ai_query_engine"):
        monkeypatch.setattr(f"app.services.{module}.ollama_post", fake.post)
    monkeypatch.setattr(dataset_service, "_pdf_slot", asyncio.Semaphore(1))

    clients = []

    async def guest():
        client = AsyncClient(transport=ASGITransport(app=app), base_url="http://test")
        clients.append(client)
        assert (await client.post("/api/auth/guest")).status_code == 200
        return client

    yield guest, fake, mock_db
    await settle()
    for client in clients:
        await client.aclose()


async def settle():
    while dataset_service._background:
        await asyncio.gather(*dataset_service._background)


async def upload(client, name, data):
    resp = await client.post("/api/datasets/upload", files={"file": (name, data)})
    assert resp.status_code == 200, resp.text
    await settle()
    return (await client.get(f"/api/datasets/{resp.json()['id']}")).json()


async def ask(client, question, **extra):
    resp = await client.post("/api/query", json={"question": question, **extra})
    assert resp.status_code == 200, resp.text
    return resp.json()


async def test_question_follow_up_and_page_reference(app_env):
    guest, fake, _ = app_env
    client = await guest()
    doc = await upload(client, "contract.pdf", CONTRACT)
    assert (doc["status"], doc["content_type"], doc["page_count"]) == ("ready", "knowledge", 3)

    first = await ask(client, "What is the notice period for termination?")
    assert first["answer"] == "Ninety days [Page 2]."
    assert [(s["document"], s["page"]) for s in first["sources"]] == [("contract.pdf", 2)]
    assert ";" not in fake.chats[-1]["options"]["stop"]
    assert "num_ctx" not in fake.chats[-1]["options"]  # another size would reload the shared model

    history = [{"role": "user", "content": "What is the notice period for termination?"},
               {"role": "assistant", "content": first["answer"], "query_type": "knowledge"}]
    await ask(client, "Does it affect earlier amounts?", history=history)
    messages = fake.chats[-1]["messages"]
    assert [m["role"] for m in messages] == ["system", "user", "assistant", "user"]

    await ask(client, "What is on page 3?")
    assert "Premium" in fake.chats[-1]["messages"][0]["content"]
    assert "Payment Terms" not in fake.chats[-1]["messages"][0]["content"]

    fake.reply = "I couldn't find that in your documents."
    assert (await ask(client, "Who is the CEO?"))["sources"] == []


async def test_summary_is_cached_and_asks_which_document(app_env):
    guest, fake, _ = app_env
    client = await guest()
    doc = await upload(client, "contract.pdf", CONTRACT)
    fake.reply = "A service agreement. Notice is ninety days (Page 2). Invented (Page 99)."
    result = await ask(client, "Summarize this document")
    assert result["answer"] == "A service agreement. Notice is ninety days (Page 2). Invented."
    assert [s["page"] for s in result["sources"]] == [2]
    calls = len(fake.chats)
    assert (await ask(client, "Summarize this document"))["answer"] == result["answer"]
    assert len(fake.chats) == calls

    await upload(client, "other.pdf", CONTRACT)
    options = (await ask(client, "Summarize this document"))["dataset_options"]
    assert {o["label"] for o in options} == {"contract.pdf", "other.pdf"}
    assert (await ask(client, "Summarize this document", dataset_ids=[doc["id"]]))["answer"] == result["answer"]


async def test_users_cannot_reach_each_others_documents(app_env):
    guest, fake, _ = app_env
    alice, bob = await guest(), await guest()
    secret = await upload(alice, "secret.pdf", make_pdf([paragraph(["The zebra project budget is 98765 euros."], 60)]))
    await upload(bob, "contract.pdf", CONTRACT)

    for extra in ({}, {"dataset_ids": None}):
        await ask(bob, "What is the zebra project budget?", **extra)
        assert "98765" not in json.dumps(fake.chats[-1])
    denied = await bob.post("/api/query", json={"question": "zebra budget", "dataset_ids": [secret["id"]]})
    assert denied.status_code == 400
    assert (await bob.get(f"/api/datasets/{secret['id']}")).status_code == 404
    assert (await bob.delete(f"/api/datasets/{secret['id']}")).status_code == 404
    await ask(alice, "What is the zebra project budget?")
    assert "98765" in json.dumps(fake.chats[-1])


async def test_offline_model_still_finds_passages_and_catches_up(app_env):
    guest, fake, _ = app_env
    client = await guest()
    fake.online = False
    assert (await upload(client, "contract.pdf", CONTRACT))["status"] == "ready"
    result = await ask(client, "termination notice")
    assert "unavailable" in result["answer"] and "ninety days" in result["answer"]
    user_id = next(iter((settings.duckdb_dir).glob("*_knowledge.duckdb"))).name.split("_")[0]

    def missing():
        con = text_search_engine._connect(user_id)
        try:
            return con.execute("SELECT COUNT(*) FROM chunks WHERE embedding IS NULL").fetchone()[0]
        finally:
            con.close()

    assert missing() > 0
    fake.online = True
    await text_search_engine.embed_missing(user_id)
    assert missing() == 0
    assert (await ask(client, "termination notice"))["answer"] == "Ninety days [Page 2]."


async def test_csv_answers_are_unchanged_next_to_a_pdf(app_env):
    guest, fake, _ = app_env
    client = await guest()
    fake.online = False  # the offline SQL generator is deterministic
    await upload(client, "staff.csv", b"Employee ID,Department,Salary\nE1,HR,100\nE2,IT,300\nE3,IT,200\n")
    before = [await ask(client, q) for q in ("total employees", "average salary")]
    await upload(client, "contract.pdf", CONTRACT)
    after = [await ask(client, q) for q in ("total employees", "average salary")]
    assert before == after and before[0]["data"] and before[1]["data"]
    assert (await ask(client, "What does the document say about termination?"))["query_type"] == "knowledge"


async def test_documents_are_searched_when_sql_finds_nothing(app_env, monkeypatch):
    async def no_result(question, **_):
        return {"question": question, "answer": "I couldn't answer that.", "data": None}

    guest, _, _ = app_env
    client = await guest()
    await upload(client, "staff.csv", b"Employee ID,Department,Salary\nE1,HR,100\nE2,IT,300\n")
    await upload(client, "contract.pdf", CONTRACT)
    monkeypatch.setattr("app.routes.query.ask_question", no_result)
    result = await ask(client, "show notice rules")
    assert result["query_type"] == "knowledge" and result["sources"]


async def test_tabular_pdf_can_be_queried_with_sql(app_env):
    guest, fake, _ = app_env
    client = await guest()
    fake.online = False
    rows = [["Employee ID", "Department", "Salary"]] + [[f"E{i}", "IT" if i % 2 else "HR", str(100 * i)] for i in range(1, 9)]
    doc = await upload(client, "staff.pdf", make_pdf([table(rows, 60)]))
    assert doc["content_type"] == "mixed" and doc["row_count"] == 8
    assert list((await ask(client, "total employees"))["data"][0].values()) == [8]


async def test_deleting_removes_text_even_while_processing(app_env):
    guest, _, db = app_env
    client = await guest()
    doc = await upload(client, "contract.pdf", CONTRACT)
    assert (await client.delete(f"/api/datasets/{doc['id']}")).status_code == 200
    pending = (await client.post("/api/datasets/upload", files={"file": ("again.pdf", CONTRACT)})).json()
    assert pending["status"] == "processing"
    assert (await client.delete(f"/api/datasets/{pending['id']}")).status_code == 200
    await settle()
    for path in settings.duckdb_dir.glob("*_knowledge.duckdb"):
        assert text_search_engine.has_knowledge_chunks(path.name.split("_")[0]) is False
    assert not list(settings.uploads_dir.rglob("*.pdf"))


async def test_removing_an_account_removes_documents(app_env):
    from app.services.auth_service import _delete_user_data

    guest, _, db = app_env
    client = await guest()
    await upload(client, "contract.pdf", CONTRACT)
    await _delete_user_data(str((await db.datasets.find_one({}))["user_id"]))
    assert await db.datasets.count_documents({}) == 0
    assert not list(settings.duckdb_dir.iterdir())


async def test_upload_limits_and_restart(app_env):
    guest, _, db = app_env
    client = await guest()
    bad = await client.post("/api/datasets/upload", files={"file": ("x.pdf", b"hello")})
    assert bad.status_code == 400
    await dataset_service._pdf_slot.acquire()  # hold the queue
    for _ in range(dataset_service.MAX_PENDING_PDFS):
        assert (await client.post("/api/datasets/upload", files={"file": ("a.pdf", CONTRACT)})).status_code == 200
    extra = await client.post("/api/datasets/upload", files={"file": ("a.pdf", CONTRACT)})
    assert extra.status_code == 400 and "still being processed" in extra.json()["detail"]
    waiting = await client.post("/api/query", json={"question": "hi"})
    assert "still being read" in waiting.json()["detail"]
    await dataset_service.fail_interrupted_uploads()
    assert await db.datasets.count_documents({"status": "error"}) == 3
    dataset_service._pdf_slot.release()


# ── Model queue ──────────────────────────────────────────────────────

async def test_model_calls_run_one_at_a_time_and_queue_is_bounded(monkeypatch):
    running = peak = 0

    async def handle(self, request):
        nonlocal running, peak
        running += 1
        peak = max(peak, running)
        await asyncio.sleep(0.02)
        running -= 1
        return httpx.Response(200, json={}, request=request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)
    monkeypatch.setattr(ollama_client, "_slots", asyncio.Semaphore(1))
    monkeypatch.setattr(settings, "ollama_queue_size", 3)
    calls = [ollama_client.ollama_post("/api/chat", {}, 5) for _ in range(6)]
    results = await asyncio.gather(*calls, return_exceptions=True)
    assert peak == 1
    assert sum(isinstance(r, ollama_client.OllamaBusyError) for r in results) >= 1
    assert sum(r == {} for r in results) >= 3
    assert ollama_client._waiting == 0
