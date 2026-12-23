-- Offsets index the same normalized filing text used for benchmark excerpts.
ALTER TABLE rg_fact.fact ADD COLUMN IF NOT EXISTS note STRUCT(
    "text" VARCHAR, start_pos INTEGER, end_pos INTEGER, body_sha256 VARCHAR
);
ALTER TABLE rg_fact.fact ADD COLUMN IF NOT EXISTS source_missing BOOLEAN;
