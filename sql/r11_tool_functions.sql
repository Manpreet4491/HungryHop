-- R11: the agent's four UC tool functions (catalog hop, schema genai).
-- All verified on serverless compute AND on the SQL warehouse (d69ebee515cdbada), 2026-11-30.
-- CHAT_MODEL databricks-meta-llama-3-3-70b-instruct at temperature 0 (inside answer_sop_question only;
-- decide_compensation NEVER calls a model).

-- ============================================================
-- R11a: lookup_order — stored facts for ONE order (gold.orders_enriched)
--        plus its most recent support ticket issue code. No policy, no compensation logic.
-- ============================================================
CREATE OR REPLACE FUNCTION hop.genai.lookup_order(order_id STRING)
RETURNS TABLE (
  order_id STRING, status STRING, delivery_class STRING, promised_minutes INT,
  order_value DOUBLE, customer_id STRING, customer_tier STRING,
  delivery_zone_id STRING, zone_city STRING, restaurant_id STRING, restaurant_name STRING,
  rider_id STRING, platform STRING, placed_ts TIMESTAMP, accepted_ts TIMESTAMP,
  picked_up_ts TIMESTAMP, delivered_ts TIMESTAMP, cancelled_ts TIMESTAMP, cancelled_by STRING,
  actual_minutes DOUBLE, minutes_past_promise DOUBLE,
  ticket_id STRING, ticket_issue_code STRING
)
COMMENT 'Stored facts for one order plus its most recent support ticket issue code. No policy, no compensation logic.'
RETURN
  SELECT o.order_id, o.status, o.delivery_class, o.promised_minutes,
         o.order_value, o.customer_id, o.customer_tier,
         o.delivery_zone_id, o.zone_city, o.restaurant_id, o.restaurant_name,
         o.rider_id, o.platform, o.placed_ts, o.accepted_ts,
         o.picked_up_ts, o.delivered_ts, o.cancelled_ts, o.cancelled_by,
         o.actual_minutes, o.minutes_past_promise,
         t.ticket_id, t.issue_code AS ticket_issue_code
  FROM hop.gold.orders_enriched o
  LEFT JOIN (
    SELECT ticket_id, order_id, issue_code, created_ts,
           row_number() OVER (PARTITION BY order_id ORDER BY created_ts DESC) AS rn
    FROM hop.raw.support_tickets
  ) t ON t.order_id = o.order_id AND t.rn = 1
  WHERE o.order_id = lookup_order.order_id;

-- ============================================================
-- R11b: search_sop — hybrid (BM25+vector) top-5 over the SOP binder
-- ============================================================
CREATE OR REPLACE FUNCTION hop.genai.search_sop(query STRING)
RETURNS TABLE (chunk_id STRING, doc_name STRING, heading STRING, text STRING, score DOUBLE)
COMMENT 'Hybrid (BM25+vector) search over the HungryHop SOP binder; top 5 chunks. For SOP rules, never for order data.'
RETURN
  SELECT chunk_id, doc_name, heading, text, search_score AS score
  FROM vector_search(
    INDEX => 'hop.genai.sop_chunks_idx',
    query_text => query,
    query_type => 'HYBRID',
    num_results => 5);

-- ============================================================
-- R11c: decide_compensation — deterministic per the SOP binder. NEVER calls a model.
--        Facts (doc 01): fault, delivered?, late beyond its class threshold?, tier.
--        Late: instant > 5, standard > 20 (docs 03/04). Cancelled is never late.
--        Coupon: base 40/60; tier multiplier free x1, hop_plus x1.5, hop_pro x2, only
--        when restaurant/rider at fault (doc 05). Customer fault: nothing.
--        Refund: cancelled + customer not at fault -> 100% of order value (doc 06).
-- ============================================================
CREATE OR REPLACE FUNCTION hop.genai.decide_compensation(
  issue_code STRING, order_status STRING, delivery_class STRING,
  minutes_past_promise DOUBLE, customer_tier STRING, order_value DOUBLE)
RETURNS STRING
COMMENT 'Deterministic compensation decision per the SOP binder. Returns a JSON string; never calls a model.'
RETURN
  with params as (
    select issue_code as ic, order_status as st, delivery_class as dc,
           minutes_past_promise as mpp, customer_tier as tier, order_value as ov
  ),
  facts as (
    select
      case
        when ic in ('KITCHEN_DELAY', 'WRONG_ITEM') then 'restaurant'
        when ic in ('RIDER_DELAY', 'DAMAGED_IN_TRANSIT') then 'rider'
        when ic = 'CUSTOMER_UNAVAILABLE' then 'customer'
        else 'unknown'
      end as fault_party,
      st, dc, mpp, tier, ov,
      case when dc = 'instant' then 5 when dc = 'standard' then 20 end as late_after,
      case when dc = 'instant' then 40.0 when dc = 'standard' then 60.0 end as base_coupon,
      case tier when 'free' then 1.0 when 'hop_plus' then 1.5 when 'hop_pro' then 2.0 else 1.0 end as tier_mult
    from params
  ),
  computed as (
    select f.*,
      case
        when st = 'cancelled' and fault_party = 'customer' then 'NONE'
        when st = 'cancelled' then 'REFUND'
        when fault_party = 'customer' then 'NONE'
        when mpp is null or late_after is null then 'NONE'
        when mpp <= late_after then 'NONE'
        else 'COUPON'
      end as decision,
      case
        when st = 'cancelled' then 0.0
        when fault_party = 'customer' then 0.0
        when mpp is null or late_after is null then 0.0
        when mpp <= late_after then 0.0
        when fault_party = 'unknown' then round(base_coupon, 2)
        else round(base_coupon * tier_mult, 2)
      end as coupon_amount,
      case
        when st = 'cancelled' and fault_party <> 'customer' then round(ov, 2)
        else 0.0
      end as refund_amount,
      case
        when st = 'cancelled' and fault_party = 'customer' then 'CANCELLED_CUSTOMER_FAULT_NO_REFUND'
        when st = 'cancelled' then 'CANCELLED_REFUND_FULL'
        when fault_party = 'customer' then 'CUSTOMER_FAULT_NO_COMPENSATION'
        when mpp is null or late_after is null then 'NOT_DELIVERED_OR_BAD_CLASS'
        when mpp <= late_after then 'ON_TIME_NO_COMPENSATION'
        when fault_party = 'unknown' then 'LATE_COUPON_BASE_NO_MULTIPLIER'
        else 'LATE_COUPON_WITH_TIER_MULTIPLIER'
      end as reason_code
    from facts f
  )
select to_json(named_struct(
         'decision', decision, 'coupon_amount', coupon_amount, 'refund_amount', refund_amount,
         'reason_code', reason_code, 'fault_party', fault_party, 'tier_multiplier', tier_mult))
from computed;

-- ============================================================
-- R11d: answer_sop_question — grounded SOP Q&A (hybrid retrieval + LLM, temp 0).
--        Returns JSON {answer, cited_chunk_ids}; exactly "not in sop" + no citations
--        when the binder has no answer. Bare chunk ids, 1-5, intersected with the
--        retrieved set. Tolerant regex fallback because the LLM sometimes emits
--        malformed JSON (raw newline inside the answer string breaks from_json).
-- ============================================================
CREATE OR REPLACE FUNCTION hop.genai.answer_sop_question(question STRING)
RETURNS STRING
COMMENT 'Grounded answer over the SOP binder: hybrid top-5 retrieval + LLM (temp 0). Returns JSON {answer, cited_chunk_ids}; exactly "not in sop" with no citations when the binder has no answer.'
RETURN
WITH hits AS (
  SELECT chunk_id, text FROM hop.genai.search_sop(question)
),
ctx AS (
  SELECT collect_list(chunk_id) AS retrieved_ids,
         concat_ws('\n\n', collect_list(concat('[', chunk_id, ']\n', text, '\n'))) AS chunks
  FROM hits
),
p AS (
  SELECT concat(
    'You answer questions about HungryHop delivery SOPs. Read the cited chunks carefully — the answer is usually there. ',
    'Use ONLY the cited chunks — never outside knowledge. Answer in 1-3 complete sentences on one line, quoting key numbers, names and codes exactly as the chunks state them. ',
    'Cite in cited_chunk_ids ONLY the chunk ids you actually used (bare ids, no brackets). ',
    'Only if after careful reading the chunks truly do not contain the answer, set answer to exactly "not in sop" and cited_chunk_ids to an empty array.\n\n',
    'Question: ', question, '\n\nChunks:\n', chunks) AS prompt,
    retrieved_ids
  FROM ctx
),
r AS (
  -- responseFormat DDL needs exactly ONE top-level field; the reply comes back flat.
  SELECT cast(ai_query('system.ai.meta-llama-3-3-70b-instruct', prompt,
              responseFormat => 'STRUCT<result:STRUCT<answer STRING, cited_chunk_ids ARRAY<STRING>>>',
              modelParameters => named_struct('temperature', 0.0)) AS STRING) AS reply,
         retrieved_ids
  FROM p
),
parsed AS (
  SELECT from_json(reply, 'STRUCT<answer STRING, cited_chunk_ids ARRAY<STRING>>') AS a, reply, retrieved_ids FROM r
),
final AS (
  SELECT
    CASE WHEN a.answer IS NOT NULL THEN regexp_replace(a.answer, '\\s+', ' ')
         ELSE regexp_replace(regexp_extract(reply, '"answer" *: *"([^"]*)"', 1), '\\s+', ' ') END AS answer,
    CASE WHEN size(coalesce(a.cited_chunk_ids, array())) > 0 THEN a.cited_chunk_ids
         ELSE regexp_extract_all(reply, '[0-9]{2}_[A-Za-z_]+[.]md#[a-z0-9-]+') END AS cited,
    retrieved_ids
  FROM parsed
)
SELECT to_json(named_struct(
         'answer', CASE WHEN coalesce(answer, '') = '' THEN 'not in sop' ELSE answer END,
         'cited_chunk_ids',
         CASE WHEN lower(coalesce(answer, '')) = 'not in sop' THEN array()
              ELSE slice(array_intersect(cited, retrieved_ids), 1, 5) END))
FROM final;
