-- R10b: hop.genai.sop_chunks — one chunk per ## section; text = # title + Applies to: + ## heading + body
-- chunk_id = '<doc file name>#<slug of heading>' (lowercase, spaces -> hyphens) — matches gold_set.json expected_chunks.
-- NOTE: built via the Files API in Python (notebooks/r10) because read_files text mode yields one row per LINE
-- and input_file_name() is not supported on UC compute; the SQL below is the equivalent for a warehouse run.

CREATE OR REPLACE TABLE hop.genai.sop_chunks
TBLPROPERTIES ('delta.enableChangeDataFeed' = true) AS
WITH docs AS (
  SELECT
    regexp_extract(_metadata.file_path, '([^/]+)\\.md$', 1) AS doc_stem,
    value AS content
  FROM read_files('/Volumes/hop/raw/landing/sop_docs/', format => 'text', wholetext => true)
),
pre AS (
  SELECT
    concat(doc_stem, '.md') AS doc_name,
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
  concat(doc_name, '#', lower(regexp_replace(regexp_extract(section, '^([^\\n]+)', 1), ' ', '-'))) AS chunk_id,
  doc_name,
  regexp_extract(section, '^([^\\n]+)', 1) AS heading,
  cast(pos - 1 AS INT) AS chunk_index,
  concat('# ', title, '\n\n', applies_line, '\n\n## ', section) AS text
FROM parts
WHERE pos > 0
ORDER BY doc_name, pos;
