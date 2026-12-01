-- R10a: load support tickets as-is and build SOP chunks (CDF enabled)

-- 1) hop.raw.support_tickets — as loaded, unchanged (CSV -> Delta, all STRING)
CREATE OR REPLACE TABLE hop.raw.support_tickets AS
SELECT * FROM read_files(
  '/Volumes/hop/raw/landing/support_tickets.csv',
  format => 'csv', header => 'true', inferSchema => 'false'
);

-- 2) hop.genai.sop_chunks — one chunk per ## section; text = # title + Applies to: + ## heading + body
CREATE OR REPLACE TABLE hop.genai.sop_chunks
TBLPROPERTIES ('delta.enableChangeDataFeed' = true) AS
WITH docs AS (
  SELECT
    regexp_extract(input_file_name(), '([^/]+)\\.md$', 1) AS doc_name,
    value AS content
  FROM text.`/Volumes/hop/raw/landing/sop_docs/`
),
pre AS (
  SELECT
    doc_name,
    content,
    regexp_extract(content, '^# ([^\\n]+)', 1) AS title,
    regexp_extract(content, 'Applies to: [^\\n]+', 0) AS applies_line
  FROM docs
),
parts AS (
  SELECT
    doc_name, title, applies_line,
    posexplode(split(content, '\n## ')) AS (pos, section)
  FROM pre
)
SELECT
  concat(doc_name, '-', lpad(cast(pos - 1 AS STRING), 2, '0')) AS chunk_id,
  doc_name,
  regexp_extract(section, '^([^\\n]+)', 1) AS heading,
  cast(pos - 1 AS INT) AS chunk_index,
  concat('# ', title, '\n\n', applies_line, '\n\n## ', section) AS text
FROM parts
WHERE pos > 0
ORDER BY doc_name, pos;
