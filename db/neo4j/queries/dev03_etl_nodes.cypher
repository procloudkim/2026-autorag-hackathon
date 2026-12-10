UNWIND $nodes AS row
MERGE (record:RG_ETL_Record {namespace: $namespace, snapshot: $snapshot, record_id: row.record_id})
SET record:$(row.label)
SET record += row.properties
RETURN count(record) AS count
