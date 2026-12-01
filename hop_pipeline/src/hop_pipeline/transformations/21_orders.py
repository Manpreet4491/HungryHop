"""hop.silver.orders — one row per CLEAN order (no quarantine rules broken).

order_id (STRING), status (STRING), customer_id (STRING), restaurant_id (STRING),
zone_id (STRING), delivery_class (STRING), promised_minutes (INT),
order_value (DOUBLE), platform (STRING), rider_id (STRING), cancelled_by (STRING),
placed_ts (TIMESTAMP), accepted_ts (TIMESTAMP), picked_up_ts (TIMESTAMP),
delivered_ts (TIMESTAMP), cancelled_ts (TIMESTAMP).
"""
from pyspark import pipelines as dp
from pyspark.sql import functions as F


@dp.materialized_view()
def orders():
    base = spark.read.table("orders_base_v").filter(F.size("failed_rules") == 0)

    return base.select(
        F.col("order_id").cast("string").alias("order_id"),
        F.when(F.col("delivered_ts").isNotNull(), F.lit("delivered"))
        .otherwise(F.lit("cancelled"))
        .cast("string")
        .alias("status"),
        F.col("customer_id").cast("string").alias("customer_id"),
        F.col("restaurant_id").cast("string").alias("restaurant_id"),
        F.col("zone_id").cast("string").alias("zone_id"),
        F.col("delivery_class").cast("string").alias("delivery_class"),
        F.col("promised_minutes").cast("int").alias("promised_minutes"),
        F.col("order_value").cast("double").alias("order_value"),
        F.col("platform").cast("string").alias("platform"),
        F.col("rider_id").cast("string").alias("rider_id"),
        F.col("cancelled_by").cast("string").alias("cancelled_by"),
        F.col("placed_ts").cast("timestamp").alias("placed_ts"),
        F.col("accepted_ts").cast("timestamp").alias("accepted_ts"),
        F.col("picked_up_ts").cast("timestamp").alias("picked_up_ts"),
        F.col("delivered_ts").cast("timestamp").alias("delivered_ts"),
        F.col("cancelled_ts").cast("timestamp").alias("cancelled_ts"),
    )