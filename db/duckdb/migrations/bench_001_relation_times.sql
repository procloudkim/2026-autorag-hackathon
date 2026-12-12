CREATE TABLE relation_times (
    relation_id VARCHAR NOT NULL,
    evidence_id VARCHAR NOT NULL,
    known_on DATE NOT NULL,
    valid_from DATE,
    valid_to DATE,
    replaced_at DATE,
    CHECK (replaced_at = known_on),
    CHECK (valid_from < valid_to),
    CHECK (coalesce(valid_from, valid_to, replaced_at) IS NOT NULL),
    PRIMARY KEY (relation_id, evidence_id)
);
