"""hop.gold.orders_enriched — one row per clean order, facts only (R4).

Enriches hop.silver.orders with customer, zone and rider attributes, plus the
restaurant name / zone / rating of the SCD2 version IN FORCE AT placed_ts
(temporal join, left join keeps every order).

Stage minutes (seconds / 60.0, DOUBLE):
  placed_to_accepted_minutes = accepted_ts - placed_ts
  prep_minutes               = picked_up_ts - accepted_ts
  actual_minutes             = delivered_ts - placed_ts
  minutes_past_promise       = actual_minutes - promised_minutes
Cancelled orders carry NULLs for every post-placed stage.

NO policy columns: no is_late / late / eligible / fault / compensation /
amount / reason_code — decisions belong to the compensation copilot.
"""
from pyspark import pipelines as dp
from pyspark.sql import functions as F


@dp.materialized_view(name="hop.gold.orders_enriched")
def orders_enriched():
    o = spark.read.table("orders")

    dim = spark.read.table("dim_restaurant_scd2").select(
        F.col("restaurant_id").alias("dim_restaurant_id"),
        F.col("name").alias("restaurant_name"),
        F.col("zone_id").alias("restaurant_zone_id_at_order"),
        F.col("rating").alias("restaurant_rating_at_order"),
        F.col("__START_AT").alias("v_start"),
        F.col("__END_AT").alias("v_end"),
    )

    customers = spark.read.table("customers_v").select(
        F.col("customer_id"),
        F.col("city").alias("customer_city"),
        F.col("tier").alias("customer_tier"),
    )

    zones = spark.read.table("zones_v").select(
        F.col("zone_id"),
        F.col("city").alias("zone_city"),
        F.col("zone_type"),
    )

    j = (
        o.join(dim, on=(
            (F.col("restaurant_id") == F.col("dim_restaurant_id"))
            & (F.col("placed_ts") >= F.col("v_start"))
            & (F.col("v_end").isNull() | (F.col("placed_ts") < F.col("v_end")))
        ), how="left")
        .join(customers, on="customer_id", how="left")
        .join(zones, on="zone_id", how="left")
    )

    actual_minutes = (
        (F.unix_timestamp("delivered_ts") - F.unix_timestamp("placed_ts")) / 60.0
    )

    return j.select(
        F.col("order_id").cast("string").alias("order_id"),
        F.col("status").cast("string").alias("status"),
        F.col("delivery_class").cast("string").alias("delivery_class"),
        F.col("promised_minutes").cast("int").alias("promised_minutes"),
        F.col("order_value").cast("double").alias("order_value"),
        F.col("customer_id").cast("string").alias("customer_id"),
        F.col("customer_city").cast("string").alias("customer_city"),
        F.col("customer_tier").cast("string").alias("customer_tier"),
        F.col("zone_id").cast("string").alias("delivery_zone_id"),
        F.col("zone_city").cast("string").alias("zone_city"),
        F.col("zone_type").cast("string").alias("zone_type"),
        F.col("restaurant_id").cast("string").alias("restaurant_id"),
        F.col("restaurant_name").cast("string").alias("restaurant_name"),
        F.col("restaurant_zone_id_at_order").cast("string").alias("restaurant_zone_id_at_order"),
        F.col("restaurant_rating_at_order").cast("double").alias("restaurant_rating_at_order"),
        F.col("rider_id").cast("string").alias("rider_id"),
        F.col("platform").cast("string").alias("platform"),
        F.col("placed_ts").cast("timestamp").alias("placed_ts"),
        F.col("accepted_ts").cast("timestamp").alias("accepted_ts"),
        F.col("picked_up_ts").cast("timestamp").alias("picked_up_ts"),
        F.col("delivered_ts").cast("timestamp").alias("delivered_ts"),
        F.col("cancelled_ts").cast("timestamp").alias("cancelled_ts"),
        F.col("cancelled_by").cast("string").alias("cancelled_by"),
        F.to_date("placed_ts").alias("placed_date"),
        ((F.unix_timestamp("accepted_ts") - F.unix_timestamp("placed_ts")) / 60.0)
        .cast("double").alias("placed_to_accepted_minutes"),
        ((F.unix_timestamp("picked_up_ts") - F.unix_timestamp("accepted_ts")) / 60.0)
        .cast("double").alias("prep_minutes"),
        actual_minutes.cast("double").alias("actual_minutes"),
        (actual_minutes - F.col("promised_minutes")).cast("double")
        .alias("minutes_past_promise"),
    )