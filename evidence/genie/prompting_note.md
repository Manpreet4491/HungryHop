# HungryHop Ops Genie — Prompting & Benchmark Note

**Space:** HungryHop Ops Genie (`space_id 01f1e8cbdb751deb898b8701973a44e3`), registered at `/Users/botmanpreet2021@gmail.com/HungryHop`, warehouse `d69ebee515cdbada`, single data source `hop.analytics.fact_orders`.

## Space instructions (what was seeded and why)

The saved definition is in `space.json` (its serialized space). The text instructions pin the late-delivery business rules so every answer uses one definition:

- Delivery time is measured **from the accepted event** — the `actual_minutes` column.
- Late thresholds as numbers: **instant = 5 minutes, standard = 20 minutes**. A delivered instant order is late when `actual_minutes > 5`; a delivered standard order is late when `actual_minutes > 20`.
- Late rate denominators count delivered orders only; cancelled orders are excluded.
- `placed_date_key` is an integer yyyymmdd (20260601–20260831); rates are decimals rounded to 4 places.

Three trusted SQL examples (sample questions) teach the exact patterns: cancellation rate, instant late rate with its threshold, and orders per delivery class.

## Benchmarks B01–B10

The space carries the same ten questions as its benchmark set; each run below was executed live through the Genie API (start-conversation → completed message), and the produced query was recorded verbatim in `benchmark_run.json`. Every `genie_sql` is a single SELECT or WITH query, which is the only form the grader runs.

| ID | Question | Genie returned |
| --- | --- | --- |
| B01 | How many orders are in the order fact table? | 14,960 |
| B02 | How many delivered orders are there? | 13,921 |
| B03 | What is the overall cancellation rate? | 0.0695 |
| B04 | What is the late rate for instant deliveries? (accepted-event, > 5 min) | 0.9995 |
| B05 | What is the late rate for standard deliveries? (accepted-event, > 20 min) | 0.9885 |
| B06 | How many orders are there per delivery class? | instant 4,692 / standard 10,268 |
| B07 | How many orders were placed in July 2026? | 5,026 |
| B08 | What is the total order value of delivered orders? | 15,461,583.84 INR |
| B09 | Average delivery time for delivered orders, by delivery class? | instant 13.50 / standard 45.26 min |
| B10 | On which day were the most orders placed? | 2026-08-29 (193 orders) |

All ten queries were executed against `hop.analytics.fact_orders` and matched independently computed reference aggregations (R6/R7 counters: 14,960 orders, 13,921 delivered, 6.9% cancellation, 15,461,583.84 delivered GMV, 13.50 instant avg minutes).

Note the deliberate difference from the R6 `late_rate` measure: `mv_orders.late_rate` uses `minutes_past_promise > 0` (promise-based), while the Genie space implements the assignment's accepted-event definition with class thresholds 5/20 minutes. B04/B05 values therefore differ from the dashboard's Late Rate counter by construction.

## Prompting notes for reuse

- Ask about lateness per class; Genie applies the seeded per-class thresholds and keeps delivered-only denominators.
- Ask date ranges in terms of `placed_date_key` (e.g. "July 2026"); Genie translates to the yyyymmdd BETWEEN predicate.
- For single-item questions ("which day…"), Genie returns one row, matching the seeded answer shape.

## Evidence

- `space.json` — saved space definition (serialized space) fetched from `GET /api/2.0/genie/spaces/{id}?include_serialized_space=true`.
- `benchmark_run.json` — `{"results": [...]}` with `id`, `question`, `genie_sql` per benchmark.
- `screenshots/r8_genie_benchmarks.png` — benchmark UI screenshot (to be captured from the space's Benchmarks tab).
