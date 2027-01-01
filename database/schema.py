SCHEMA = """
CREATE TABLE IF NOT EXISTS inspections (
    id TEXT PRIMARY KEY,
    created_at TEXT NOT NULL,
    product_name TEXT NOT NULL,
    category TEXT NOT NULL,
    image_ref TEXT NOT NULL,
    quality_status TEXT NOT NULL,
    grade TEXT NOT NULL,
    explanation TEXT NOT NULL,
    uncertainty TEXT NOT NULL,
    model_config_json TEXT NOT NULL,
    result_json TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS findings (
    inspection_id TEXT NOT NULL REFERENCES inspections(id) ON DELETE CASCADE,
    position INTEGER NOT NULL,
    name TEXT NOT NULL,
    location TEXT NOT NULL,
    severity TEXT NOT NULL,
    evidence TEXT NOT NULL,
    verdict TEXT NOT NULL,
    review_note TEXT NOT NULL,
    PRIMARY KEY (inspection_id, position)
);
CREATE INDEX IF NOT EXISTS inspection_date ON inspections(created_at DESC);
CREATE TABLE IF NOT EXISTS inspection_owners (
    inspection_id TEXT PRIMARY KEY REFERENCES inspections(id) ON DELETE CASCADE,
    owner TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS inspection_owner ON inspection_owners(owner);
"""
