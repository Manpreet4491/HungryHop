"""orders_base_v — one row per order rebuilt from event streams + quarantine flags.

Rebuild: for each event type keep the earliest event_ts; attributes (customer,
rider, cancelled_by, ...) come from that earliest event. Ties broken by event_id.

Quarantine rules (failed_rules): Q-A unknown reference, Q-B terminal state,
Q-C clock runs backwards, Q-D bad values.
"""
from pyspark import pipelines as dp
from pyspark.sql import functions as F


@dp.temporary_view()
def orders_base_v():
    ev = (
        spark.read.table("order_events_dedup")
        .withColumn("ts", F.to_timestamp("event_ts"))
    )

    tie = F.struct(F.col("ts"), F.col("event_id"))
    is_placed = F.col("event_type") == "placed"
    is_picked = F.col("event_type") == "picked_up"
    is_cancelled = F.col("event_type") == "cancelled"

    base = ev.groupBy("order_id").agg(
        F.count(F.when(F.col("event_type") == "delivered", True)).alias("n_delivered"),
        F.count(F.when(F.col("event_type") == "cancelled", True)).alias("n_cancelled"),
        # earliest timestamps per event type
        F.min(F.when(F.col("event_type") == "placed", F.col("ts"))).alias("placed_ts"),
        F.min(F.when(F.col("event_type") == "accepted", F.col("ts"))).alias("accepted_ts"),
        F.min(F.when(is_picked, F.col("ts"))).alias("picked_up_ts"),
        F.min(F.when(F.col("event_type") == "delivered", F.col("ts"))).alias("delivered_ts"),
        F.min(F.when(is_cancelled, F.col("ts"))).alias("cancelled_ts"),
        # attributes from the earliest event of each type
        F.min_by(F.when(is_placed, F.col("customer_id")), F.when(is_placed, tie)).alias("customer_id"),
        F.min_by(F.when(is_placed, F.col("restaurant_id")), F.when(is_placed, tie)).alias("restaurant_id"),
        F.min_by(F.when(is_placed, F.col("zone_id")), F.when(is_placed, tie)).alias("zone_id"),
        F.min_by(F.when(is_placed, F.col("delivery_class")), F.when(is_placed, tie)).alias("delivery_class"),
        F.min_by(F.when(is_placed, F.col("promised_minutes")), F.when(is_placed, tie)).alias("promised_minutes"),
        F.min_by(F.when(is_placed, F.col("order_value")), F.when(is_placed, tie)).alias("order_value"),
        F.min_by(F.when(is_placed, F.col("platform")), F.when(is_placed, tie)).alias("platform"),
        F.min_by(F.when(is_picked, F.col("rider_id")), F.when(is_picked, tie)).alias("rider_id"),
        F.min_by(F.when(is_cancelled, F.col("cancelled_by")), F.when(is_cancelled, tie)).alias("cancelled_by"),
    )

    # Q-A unknown reference: customer / restaurant / zone unknown, or a named rider unknown
    # Reference keys are aliased so the base columns stay intact (a USING join would
    # coalesce the key and hide nulls).
    known_customers = spark.read.table("customers_v").select(
        F.col("customer_id").alias("known_customer_id"))
    known_restaurants = spark.read.table("restaurants_feed_v").select(
        F.col("restaurant_id").alias("known_restaurant_id")).distinct()
    known_zones = spark.read.table("zones_v").select(
        F.col("zone_id").alias("known_zone_id"))
    known_riders = spark.read.table("riders_v").select(
        F.col("rider_id").alias("known_rider_id"))

    base = (
        base
        .join(known_customers, F.col("customer_id") == F.col("known_customer_id"), "left")
        .join(known_restaurants, F.col("restaurant_id") == F.col("known_restaurant_id"), "left")
        .join(known_zones, F.col("zone_id") == F.col("known_zone_id"), "left")
        .join(known_riders, F.col("rider_id") == F.col("known_rider_id"), "left")
    )

    qa = (
        F.col("customer_id").isNull()
        | F.col("known_customer_id").isNull()
        | F.col("restaurant_id").isNull()
        | F.col("known_restaurant_id").isNull()
        | F.col("zone_id").isNull()
        | F.col("known_zone_id").isNull()
        | (F.col("rider_id").isNotNull() & F.col("known_rider_id").isNull())
    )

    # Q-B terminal state: not exactly one of delivered / cancelled
    qb = ~(((F.col("n_delivered") == 1) & (F.col("n_cancelled") == 0))
           | ((F.col("n_delivered") == 0) & (F.col("n_cancelled") == 1)))

    # Q-C clock runs backwards (null-safe)
    qc = (
        F.coalesce(F.col("accepted_ts") < F.col("placed_ts"), F.lit(False))
        | F.coalesce(F.col("picked_up_ts") < F.col("accepted_ts"), F.lit(False))
        | F.coalesce(F.col("delivered_ts") < F.col("picked_up_ts"), F.lit(False))
    )

    # Q-D bad values
    qd = (
        F.coalesce(F.col("order_value") <= 0, F.lit(False))
        | F.col("delivery_class").isNull()
        | ~F.col("delivery_class").isin("instant", "standard")
        | ((F.col("delivery_class") == "instant")
           & (F.coalesce(F.col("promised_minutes"), F.lit(-1)) != 10))
        | ((F.col("delivery_class") == "standard")
           & ~F.coalesce(F.col("promised_minutes"), F.lit(-1)).isin(30, 35, 40, 45))
    )

    return base.select(
        "*",
        F.filter(
            F.array(
                F.when(qa, F.lit("Q-A")),
                F.when(qb, F.lit("Q-B")),
                F.when(qc, F.lit("Q-C")),
                F.when(qd, F.lit("Q-D")),
            ),
            lambda x: x.isNotNull(),
        ).alias("failed_rules"),
    )