import pytest
from database.db_manager import DatabaseManager


def test_round_trip(tmp_path, image, result):
    db = DatabaseManager(tmp_path)
    identifier = db.save(image, result)
    assert db.list_inspections()[0]["id"] == identifier
    row, stored, loaded = db.get(identifier)
    assert row["grade"] == result.assessment.grade
    assert stored.size == image.size
    assert loaded == result
    with db.connection() as conn:
        assert conn.execute("SELECT count(*) FROM findings").fetchone()[0] == 1
    with pytest.raises(ValueError):
        db._image_path("../../outside.png")
    with pytest.raises(KeyError):
        db.get("missing")
