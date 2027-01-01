"""SQLite metadata and UUID-named local image storage."""
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path
import re
import json
import sqlite3
from uuid import uuid4
from PIL import Image
from database.schema import SCHEMA
from inspection.schemas import InspectionResult


class DatabaseManager:
    def __init__(self, data_dir: Path):
        self.root = Path(data_dir).resolve()
        self.uploads = self.root / "uploads"
        self.uploads.mkdir(parents=True, exist_ok=True)
        self.path = self.root / "inspections.sqlite3"
        with self.connection() as db:
            db.executescript(SCHEMA)

    @contextmanager
    def connection(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys = ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def _image_path(self, ref: str) -> Path:
        if not re.fullmatch(r"[0-9a-f]{32}\.png", ref):
            raise ValueError("Invalid stored image reference")
        return self.uploads / ref

    def save(self, image: Image.Image, result: InspectionResult, owner: str | None = None) -> str:
        identifier = uuid4().hex
        ref = identifier + ".png"
        path = self._image_path(ref)
        try:
            image.save(path, format="PNG")
            with self.connection() as db:
                db.execute("""INSERT INTO inspections VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                    (identifier, datetime.now(timezone.utc).isoformat(), result.recognition.product_name,
                     result.recognition.category, ref, result.quality.status, result.assessment.grade,
                     result.assessment.explanation, result.recognition.uncertainty,
                     json.dumps(result.model_config_used), result.model_dump_json()))
                db.executemany("INSERT INTO findings VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
                    [(identifier, i, f.defect.name, f.defect.location, f.defect.severity,
                      f.defect.evidence, f.verdict, f.review_note) for i, f in enumerate(result.findings)])
                if owner is not None:
                    db.execute("INSERT INTO inspection_owners VALUES (?, ?)", (identifier, owner))
        except Exception:
            path.unlink(missing_ok=True)
            raise
        return identifier

    def list_inspections(self, limit: int = 100, owner: str | None = None) -> list[dict]:
        with self.connection() as db:
            rows = db.execute("""SELECT id, created_at, product_name, category, grade,
                                 CASE
                                   WHEN EXISTS (SELECT 1 FROM findings f WHERE f.inspection_id=inspections.id
                                                AND f.verdict='supported') THEN 'Damage detected'
                                   WHEN EXISTS (SELECT 1 FROM findings f WHERE f.inspection_id=inspections.id
                                                AND f.verdict='uncertain') THEN 'Needs review'
                                   WHEN json_extract(result_json,'$.screening')='no_signal' THEN 'No obvious damage flagged'
                                   WHEN grade='Insufficient Evidence' THEN 'Ungraded'
                                   ELSE grade END AS condition
                                 FROM inspections WHERE ? IS NULL OR id IN
                                   (SELECT inspection_id FROM inspection_owners WHERE owner = ?)
                                 ORDER BY created_at DESC LIMIT ?""", (owner, owner, limit)).fetchall()
        return [dict(row) for row in rows]

    def get(self, identifier: str, owner: str | None = None) -> tuple[dict, Image.Image, InspectionResult]:
        with self.connection() as db:
            row = db.execute("""SELECT * FROM inspections WHERE id = ? AND (? IS NULL OR EXISTS
                (SELECT 1 FROM inspection_owners WHERE inspection_id = inspections.id AND owner = ?))""",
                (identifier, owner, owner)).fetchone()
        if row is None:
            raise KeyError("Inspection not found")
        with Image.open(self._image_path(row["image_ref"])) as image:
            loaded_image = image.convert("RGB")
        return dict(row), loaded_image, InspectionResult.model_validate_json(row["result_json"])
