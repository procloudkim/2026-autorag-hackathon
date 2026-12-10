CALL () {
    MATCH (record:RG_ETL_Record {namespace: $namespace, snapshot: $snapshot})
    RETURN count(record) AS nodes
}
CALL () {
    MATCH ()-[edge {namespace: $namespace, snapshot: $snapshot}]->()
    WHERE type(edge) STARTS WITH 'RG_ETL_'
    RETURN count(edge) AS relationships
}
RETURN nodes, relationships
