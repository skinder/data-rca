# Describe tables before querying them

Prefer the connector's own describe or schema tool. Otherwise use the metadata queries below. Metadata queries are cheap; do not sample a large table to learn its structure.

## What to record

| Item | Why it matters |
|---|---|
| Type (table, view, external) | A view hides base tables. Read its definition and describe those too |
| Partition column, type and granularity | Every later query must filter on it |
| Clustering, sort key or indexes | Useful second filter |
| Row count and size | Decides whether a full scan is acceptable |
| Table and column comments | Definitions, units, time zones, deprecated fields, known caveats |
| Grain and key | Needed for correct counts and joins |
| Date columns | Separate event time, load time and partition date |
| Candidate dimensions | Region, device type, OS, app version, source and similar |
| Latest partition or load | Shows staleness immediately |

Comments can be missing or outdated. If a comment conflicts with the data, report the conflict. If a field that matters has no description, look in the pipeline code or a data catalog, then ask. Mark any meaning you inferred as an assumption.

## Metadata by platform

**BigQuery**

```sql
SELECT column_name, data_type, is_partitioning_column, clustering_ordinal_position
FROM dataset.INFORMATION_SCHEMA.COLUMNS WHERE table_name = 'my_table';

SELECT field_path, description
FROM dataset.INFORMATION_SCHEMA.COLUMN_FIELD_PATHS WHERE table_name = 'my_table';

SELECT option_name, option_value
FROM dataset.INFORMATION_SCHEMA.TABLE_OPTIONS WHERE table_name = 'my_table';

SELECT partition_id, total_rows, last_modified_time
FROM dataset.INFORMATION_SCHEMA.PARTITIONS
WHERE table_name = 'my_table' ORDER BY partition_id DESC LIMIT 30;
```

Ingestion-time partitioned tables use the pseudocolumn `_PARTITIONDATE` or `_PARTITIONTIME`. Use a dry run to see the bytes a query will scan.

**Snowflake**

```sql
DESCRIBE TABLE my_schema.my_table;
SHOW TABLES LIKE 'my_table' IN SCHEMA my_schema;
```

Read `comment`, `cluster_by`, `rows` and `bytes`. There are no user-defined partitions on standard tables: filter on the clustering key or the load-ordered date so that micro-partitions are pruned.

**Databricks and Spark**

```sql
DESCRIBE TABLE EXTENDED my_table;
DESCRIBE DETAIL my_table;
SHOW PARTITIONS my_table;
```

`DESCRIBE DETAIL` is for Delta tables. `SHOW PARTITIONS` fails on an unpartitioned table.

**Trino, Athena and Hive**

```sql
SHOW CREATE TABLE my_table;
DESCRIBE my_table;
```

List partitions with `SHOW PARTITIONS my_table` in Athena and Hive, or `SELECT * FROM "my_table$partitions"` in Trino.

**PostgreSQL**

```sql
SELECT c.reltuples AS estimated_rows,
       pg_get_partkeydef(c.oid) AS partition_key,
       obj_description(c.oid, 'pg_class') AS table_comment
FROM pg_class c WHERE c.oid = 'my_schema.my_table'::regclass;

SELECT a.attname, format_type(a.atttypid, a.atttypmod) AS data_type,
       col_description(a.attrelid, a.attnum) AS column_comment
FROM pg_attribute a
WHERE a.attrelid = 'my_schema.my_table'::regclass AND a.attnum > 0 AND NOT a.attisdropped
ORDER BY a.attnum;
```

**Redshift**

```sql
SELECT "schema", "table", diststyle, sortkey1, size AS size_mb, tbl_rows, stats_off
FROM svv_table_info
WHERE "schema" = 'my_schema' AND "table" = 'my_table';

SELECT CASE WHEN d.objsubid = 0 THEN '(table)' ELSE a.attname END AS object_name, d.description
FROM pg_class c
JOIN pg_namespace n ON n.oid = c.relnamespace
JOIN pg_description d ON d.objoid = c.oid
LEFT JOIN pg_attribute a ON a.attrelid = c.oid AND a.attnum = d.objsubid
WHERE n.nspname = 'my_schema' AND c.relname = 'my_table';

SELECT schemaname, tablename, "values", location
FROM svv_external_partitions
WHERE schemaname = 'my_external_schema' AND tablename = 'my_table';
```

Local Redshift tables have no partitions: filter on the sort key. Only external (Spectrum) tables are partitioned. `svv_table_info` does not list empty tables.

**MySQL**

```sql
SELECT table_comment, table_rows, data_length
FROM information_schema.tables
WHERE table_schema = 'my_db' AND table_name = 'my_table';

SELECT column_name, column_type, column_key, column_comment
FROM information_schema.columns
WHERE table_schema = 'my_db' AND table_name = 'my_table'
ORDER BY ordinal_position;

SELECT partition_name, partition_method, partition_expression, partition_description, table_rows
FROM information_schema.partitions
WHERE table_schema = 'my_db' AND table_name = 'my_table';
```

Row counts are estimates for InnoDB. An unpartitioned table returns one row with a null `partition_name`; then filter on an index, shown by `SHOW INDEX FROM my_table`.

**SQL Server:** `sys.columns` and `sys.indexes` for structure, `sys.extended_properties` (usually `MS_Description`) for descriptions, `sys.partitions` for partitions.

**ClickHouse:** `system.tables` (`partition_key`, `sorting_key`, `comment`) and `system.columns` (`comment`).

**SQLite:** `SELECT sql FROM sqlite_master`, which keeps comments written in the DDL.

## Use the partition correctly

- Filter with constants on the raw partition column. Wrapping it in a function or cast can disable pruning.
- Start with the issue window plus the baseline, not the full history.
- If the partition is load date but the issue concerns event date, filter on both. Widen the load range to include late-arriving rows.
- Select only the columns needed. `LIMIT` often does not reduce the data scanned.
- If a table has no partition or useful index, check its size first. When it is large, tell the user before running a full scan.
