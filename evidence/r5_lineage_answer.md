# R5 — Which downstream tables are built from the customer phone column?

**Question:** which downstream tables are built from `hop.raw.customers.phone`?

## Answer

Every downstream table of `hop.raw.customers.phone`, in full (catalog, schema, table):

1. **hop.gov.proof_customers_admin** — carries the phone column unmasked (built by a SELECT from `hop.raw.customers` by a user listed in `hop.gov.admin_users`, so the mask returns the full value).
2. **hop.gov.proof_customers_masked** — carries the phone column in masked form (`****` + last 4 characters, the exact else-branch of `hop.gov.mask_contact`).

There are no others. In particular:

* `hop.silver.orders` — joins to customers on `customer_id` only; it does **not** carry `email` or `phone`.
* `hop.gold.orders_enriched` — enriches with `customer_id`, `customer_city`, `customer_tier` only; it does **not** carry `email` or `phone` (R4 is deliberately policy-free and PII-free).
* `hop.gov.mask_contact` reads the phone/email values, but it is a function, not a table.

## Method

* Code inspection: the only two statements in the project that select `phone` (or `email`) out of `hop.raw.customers` build the two `hop.gov.proof_customers_*` tables; `silver.orders` / `gold.orders_enriched` reference customers only for `customer_id`, `city`, `tier`.
* System lineage: `system.access.table_lineage` shows the full pipeline graph (`hop.bronze.order_events` → `hop.silver.order_events_dedup` → `hop.silver.orders` / `hop.silver.orders_quarantine` → `hop.gold.orders_enriched`, plus `hop.silver.dim_restaurant_scd2` → `hop.gold.orders_enriched`). No edge into `orders` / `orders_enriched` originates from `hop.raw.customers` — only the two proof tables are downstream of it. The `hop.raw.customers` → `hop.gov.proof_customers_*` edges were recorded minutes before this file was written; they appear in system lineage within about an hour of table creation (lineage lag), which is why the Catalog UI lineage graph screenshot below is the visual proof.

## Screenshot

`evidence/screenshots/r5_lineage.png` — Catalog Explorer → **hop** → **raw** → **customers** → **Lineage** tab, showing the two `hop.gov.proof_customers_*` tables as the only downstream consumers of the `phone` column. (Capture from the lineage graph where `hop.raw.customers.phone` is selected as the lineage root.)
