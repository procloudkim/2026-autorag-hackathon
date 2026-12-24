-- Goes into a file of its own next to the fact store, so that the stored facts stay as they were built.
CREATE SCHEMA IF NOT EXISTS rg_fact;
CREATE TABLE IF NOT EXISTS rg_fact.item_vector (name VARCHAR PRIMARY KEY, vector FLOAT[1024]);
