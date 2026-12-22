"""Several datasets uploaded together: routing, clarification, and correct answers.

Runs the real upload and query endpoints with Ollama unreachable, which is how
the app runs when no model server is configured.
"""

import io

import pandas as pd
import pytest
from httpx import ASGITransport, AsyncClient

from app.config import settings

ORDERS = """Order ID,Customer Name,Product,Category,Quantity,Unit Price,Total Amount,Status,Order Date
1001,Ravi Kumar,Laptop,Electronics,1,50000,50000,Delivered,2024-01-05
1002,Meena Shah,Mouse,Electronics,2,500,1000,Cancelled,2024-01-06
1003,Ravi Kumar,Desk,Furniture,1,8000,8000,Delivered,2024-01-07
1004,John Paul,Chair,Furniture,4,2000,8000,Pending,2024-01-08
"""

ATTENDANCE = """Employee ID,Employee Name,Department,Date,Status
E1,Asha Rao,HR,2024-01-01,Present
E2,Vikram Jain,IT,2024-01-01,Absent
E3,Sara Ali,IT,2024-01-01,Present
E1,Asha Rao,HR,2024-01-02,Absent
E2,Vikram Jain,IT,2024-01-02,Absent
E3,Sara Ali,IT,2024-01-02,Late
"""


async def _upload(client, name, content):
    data = content.encode() if isinstance(content, str) else content
    resp = await client.post("/api/datasets/upload", files={"file": (name, data)})
    assert resp.status_code == 200, resp.text
    return resp.json()


@pytest.fixture
async def ask(mock_db, tmp_path, monkeypatch):
    from app.main import app

    monkeypatch.setattr(settings, "data_dir", str(tmp_path))
    monkeypatch.setattr(settings, "ollama_base_url", "http://127.0.0.1:9")

    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as client:
        assert (await client.post("/api/auth/guest")).status_code == 200

        async def _ask(question, **kw):
            resp = await client.post("/api/query", json={"question": question, **kw})
            assert resp.status_code == 200, resp.text
            return resp.json()

        _ask.client = client
        yield _ask


@pytest.fixture
async def two(ask):
    await _upload(ask.client, "ecommerce_orders.csv", ORDERS)
    await _upload(ask.client, "employee_attendance.csv", ATTENDANCE)
    return ask


@pytest.mark.parametrize("question,expected", [
    ("total employees", 3),
    ("Total employees?", 3),
    ("how many staff do we have", 3),
    ("total absent", 3),
    ("total absentees", 3),
    ("how many employees are absent", 2),
    ("total absent in HR", 1),
    ("how many absent on 2024-01-02", 2),
    ("how many times was Vikram Jain absent", None),
    ("how many departments", 2),
    ("total orders", 4),
    ("how many delivered orders", 2),
    ("total customers", 3),
    ("total sales", 67000),
    ("total quantity", 8),
    ("average unit price", 15125),
    ("highest total amount", 50000),
])
async def test_single_number_answers(two, question, expected):
    result = await two(question)
    if expected is None:  # not understood without a model: decline, never guess
        assert result["data"] is None
        assert "couldn't answer" in result["answer"]
        return
    assert result["data"], result["answer"]
    assert list(result["data"][0].values()) == [expected], result["sql_generated"]
    assert str(expected) in result["answer"]


async def test_grouped_and_listed(two):
    rows = (await two("total absent by department"))["data"]
    assert {r["department"]: r["count"] for r in rows} == {"IT": 2, "HR": 1}
    rows = (await two("total sales by category"))["data"]
    assert {r["category"]: r["total_amount"] for r in rows} == {"Electronics": 51000, "Furniture": 16000}
    rows = (await two("show absent employees"))["data"]
    assert len(rows) == 3 and all(r["status"] == "Absent" for r in rows)
    rows = (await two("top 2 orders by total amount"))["data"]
    assert [r["order_id"] for r in rows][0] == 1001 and len(rows) == 2


@pytest.mark.parametrize("question", ["how many rows", "show all data", "count by status", "what is the weather"])
async def test_ambiguous_question_asks_then_answers(two, question):
    result = await two(question)
    assert result["data"] is None and result["sql_generated"] is None
    assert {o["label"] for o in result["dataset_options"]} == {"ecommerce_orders.csv", "employee_attendance.csv"}

    if question == "how many rows":
        pick = next(o for o in result["dataset_options"] if "attendance" in o["label"])
        answer = await two(question, dataset_ids=[pick["id"]])
        assert answer["data"] == [{"total_count": 6}]


async def test_routing_uses_columns_and_values_when_names_are_generic(ask):
    await _upload(ask.client, "a.csv", ORDERS)
    await _upload(ask.client, "b.csv", ATTENDANCE)
    assert (await ask("total employees"))["data"] == [{"total_count": 3}]
    assert (await ask("total absent"))["data"] == [{"total_count": 3}]
    assert (await ask("total orders"))["data"] == [{"total_count": 4}]


async def test_uncertain_aggregates_decline(two):
    for question in ("total orders above 5000", "percentage of employees absent", "total employees not absent", "total absent in january"):
        result = await two(question)
        assert result["data"] is None, (question, result["sql_generated"])


async def test_llm_only_sees_the_relevant_schema(two, monkeypatch):
    from app.services import ai_query_engine
    prompts = []

    async def fake(messages, temperature=0.0):
        prompts.append(messages[0]["content"])
        return ""

    monkeypatch.setattr(ai_query_engine, "_call_ollama", fake)
    await two("total employees")
    assert "employee_attendance" in prompts[0] and "ecommerce_orders" not in prompts[0]


async def test_cross_table_and_same_layout_tables_are_combined(two):
    from app.services.table_router import route_tables
    user_id = (await two.client.get("/api/auth/me")).json()["user"]["id"]
    route = route_tables(user_id, "orders with unit price for each absent employee")
    assert set(route.tables) == {"ecommerce_orders", "employee_attendance"}

    await _upload(two.client, "employee_attendance_february.csv", ATTENDANCE)
    assert len(route_tables(user_id, "total absent").tables) == 2
    assert route_tables(user_id, "total absent in february").tables == ["employee_attendance_february"]


async def test_listing_has_filename_and_excel_sheets(ask):
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as writer:
        pd.DataFrame({"City": ["Pune"], "Sales": [5]}).to_excel(writer, sheet_name="North", index=False)
        pd.DataFrame({"City": ["Goa"], "Sales": [7]}).to_excel(writer, sheet_name="South", index=False)
        pd.DataFrame().to_excel(writer, sheet_name="Blank", index=False)
    await _upload(ask.client, "Regional Sales.xlsx", buf.getvalue())
    await _upload(ask.client, "employee_attendance.csv", ATTENDANCE)

    listed = (await ask.client.get("/api/datasets")).json()["datasets"]
    sheets = {d["original_filename"]: d["sheet_names"] for d in listed}
    assert sheets == {"Regional Sales.xlsx": ["North", "South"], "employee_attendance.csv": None}
    assert "Regional Sales.xlsx · North · South" in {
        o["label"] for o in (await ask("how many rows"))["dataset_options"]
    }


def test_answer_check_keeps_numbers_quoted_from_the_question():
    from app.services.ai_query_engine import _validate_answer
    text = "There are 3 orders above 5,000."
    assert _validate_answer(text, [{"n": 3}], 1) == text
    assert _validate_answer("There are 4 orders.", [{"n": 3}], 1) == "There are 3 orders."


@pytest.mark.parametrize("sql", [
    "SELECT * FROM read_text('/etc/hostname')",
    "SELECT * FROM read_blob('/proc/self/environ')",
    "SELECT * FROM '/etc/passwd'",
])
async def test_export_cannot_read_server_files(two, sql):
    resp = await two.client.get("/api/query/export", params={"sql": sql})
    assert resp.status_code == 400
    ok = await two.client.get("/api/query/export", params={"sql": "SELECT * FROM ecommerce_orders"})
    assert ok.status_code == 200
