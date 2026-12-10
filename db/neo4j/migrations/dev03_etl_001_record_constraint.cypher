CREATE CONSTRAINT rg_etl_record_key IF NOT EXISTS
FOR (record:RG_ETL_Record)
REQUIRE (record.namespace, record.snapshot, record.record_id) IS UNIQUE
