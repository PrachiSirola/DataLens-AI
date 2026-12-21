"""List/delete of the verified example bank, scoped per user."""

import pytest

from app.services import example_bank as eb


@pytest.fixture(autouse=True)
def isolated_bank(tmp_path, monkeypatch):
    monkeypatch.setattr(eb, "BANK_PATH", tmp_path / "bank.jsonl")

    async def no_embedding(_q):
        return None

    monkeypatch.setattr(eb, "_get_embedding", no_embedding)


@pytest.mark.asyncio
async def test_list_and_delete_scoped_to_user():
    await eb.add_example("u1", "total sales", 'SELECT SUM(x) FROM "t"')
    await eb.add_example("u1", "row count", 'SELECT COUNT(*) FROM "t"')
    await eb.add_example("u2", "total sales", 'SELECT SUM(x) FROM "t"')

    mine = eb.list_examples("u1")
    assert len(mine) == 2
    assert "embedding" not in mine[0]

    assert not eb.delete_example("u1", "missing-id")
    assert eb.delete_example("u1", mine[0]["id"])
    assert [x["question"] for x in eb.list_examples("u1")] == ["row count"]
    assert len(eb.list_examples("u2")) == 1  # same content, other user: untouched
