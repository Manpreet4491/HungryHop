# Insight memo — did delivery get faster from 2026-07 to 2026-08?

## Question

A manager says average delivery time improved from July to August. Is that true? The numbers below come from `hop.analytics.r9_mix_shift`, built from delivered orders only in `hop.analytics.fact_orders` (14,960 orders, June–August 2026).

## Overall

| Month | Delivered orders | Avg actual minutes |
| --- | --- | --- |
| 2026-07 | 4,699 | 38.70 |
| 2026-08 | 4,617 | 28.87 |

On the overall number alone, the manager is right: average delivery time dropped by 9.83 minutes (about 25%) from 2026-07 to 2026-08.

## By delivery class

| Month | Instant: orders | Instant: avg min | Standard: orders | Standard: avg min |
| --- | --- | --- | --- | --- |
| 2026-07 | 934 | 13.11 | 3,765 | 45.05 |
| 2026-08 | 2,480 | 13.86 | 2,137 | 46.29 |

Within each class, delivery actually got **slower**: instant went from 13.11 to 13.86 minutes (+0.75), and standard went from 45.05 to 46.29 minutes (+1.24).

## Why the overall number misleads

The overall improvement is a mix shift, not an operational gain. Instant delivery is much faster than standard (roughly 13 vs 45 minutes), and the instant share of delivered orders jumped from 19.9% in 2026-07 (934 of 4,699) to 53.7% in 2026-08 (2,480 of 4,617). Because more than half of August's orders were instant, the combined average was pulled down even though both classes individually drifted upward. This is Simpson's paradox: the aggregate trend contradicts the trend in every subgroup.

## Recommendation

- Do not report the 38.70 → 28.87 improvement as faster delivery; it reflects customers ordering instant delivery more often, not better performance.
- Track average delivery time **per delivery class** (or against each class's promise) as the operational KPI; use the overall number only together with the mix share.
- Investigate the small per-class slowdowns (instant +0.75 min, standard +1.24 min) before they compound, and confirm the instant surge is real demand rather than a data or labeling shift.

*Source: `hop.analytics.r9_mix_shift` (6 rows: one per month per class, plus one `all` row per month), built by `sql/r9_mix_shift_build.sql` from delivered orders in `hop.analytics.fact_orders`.*
