CREATE SCHEMA IF NOT EXISTS rg_etl;
CREATE TABLE IF NOT EXISTS rg_etl.source (
    namespace VARCHAR, snapshot VARCHAR, source_id VARCHAR, url VARCHAR,
    raw_sha256 VARCHAR, filename VARCHAR, PRIMARY KEY (namespace, snapshot, source_id)
);
CREATE TABLE IF NOT EXISTS rg_etl.document (
    namespace VARCHAR, snapshot VARCHAR, document_id VARCHAR, title VARCHAR,
    published_at DATE, date_span_id VARCHAR, source_url VARCHAR,
    PRIMARY KEY (namespace, snapshot, document_id)
);
CREATE TABLE IF NOT EXISTS rg_etl.span (
    namespace VARCHAR, snapshot VARCHAR, span_id VARCHAR, document_id VARCHAR, source_id VARCHAR,
    page INTEGER, start_offset INTEGER, end_offset INTEGER, quote VARCHAR, location VARCHAR,
    normalized_sha256 VARCHAR, PRIMARY KEY (namespace, snapshot, span_id)
);
CREATE TABLE IF NOT EXISTS rg_etl.entity (
    namespace VARCHAR, snapshot VARCHAR, entity_id VARCHAR, name VARCHAR,
    PRIMARY KEY (namespace, snapshot, entity_id)
);
CREATE TABLE IF NOT EXISTS rg_etl.event (
    namespace VARCHAR, snapshot VARCHAR, event_id VARCHAR, document_id VARCHAR, event_type VARCHAR,
    subject_id VARCHAR, span_id VARCHAR, event_date DATE, details JSON,
    PRIMARY KEY (namespace, snapshot, event_id)
);
CREATE TABLE IF NOT EXISTS rg_etl.relation (
    namespace VARCHAR, snapshot VARCHAR, relation_id VARCHAR, origin_id VARCHAR, target_id VARCHAR,
    kind VARCHAR, span_id VARCHAR, stance VARCHAR, PRIMARY KEY (namespace, snapshot, relation_id)
);
