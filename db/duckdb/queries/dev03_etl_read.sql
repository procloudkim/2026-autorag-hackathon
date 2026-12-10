SELECT source_id, url, raw_sha256, filename FROM rg_etl.source WHERE namespace=? AND snapshot=? ORDER BY source_id;
SELECT document_id, title, published_at, date_span_id, source_url FROM rg_etl.document WHERE namespace=? AND snapshot=? ORDER BY document_id;
SELECT span_id, document_id, source_id, page, start_offset, end_offset, quote, location, normalized_sha256 FROM rg_etl.span WHERE namespace=? AND snapshot=? ORDER BY span_id;
SELECT entity_id, name FROM rg_etl.entity WHERE namespace=? AND snapshot=? ORDER BY entity_id;
SELECT event_id, document_id, event_type, subject_id, span_id, event_date, details FROM rg_etl.event WHERE namespace=? AND snapshot=? ORDER BY event_id;
SELECT relation_id, origin_id, target_id, kind, span_id, stance FROM rg_etl.relation WHERE namespace=? AND snapshot=? ORDER BY relation_id;
