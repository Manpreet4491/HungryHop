"""Reference datasets read from the landing volume.

Batch temporary views are consumed by the silver orders/quarantine MVs.
The streaming view feeds the Auto CDC flow into dim_restaurant_scd2.
"""
from pyspark import pipelines as dp

LANDING = "/Volumes/hop/raw/landing"


@dp.temporary_view()
def customers_v():
    return (
        spark.read.format("csv")
        .option("header", True)
        .option("inferSchema", True)
        .load(f"{LANDING}/customers.csv")
    )


@dp.temporary_view()
def zones_v():
    return (
        spark.read.format("csv")
        .option("header", True)
        .option("inferSchema", True)
        .load(f"{LANDING}/zones.csv")
    )


@dp.temporary_view()
def riders_v():
    return (
        spark.read.format("csv")
        .option("header", True)
        .option("inferSchema", True)
        .load(f"{LANDING}/riders.csv")
    )


@dp.temporary_view()
def restaurants_feed_v():
    """Batch view: every restaurant ever seen in the change feed (any op)."""
    return (
        spark.read.format("json")
        .load(f"{LANDING}/restaurants_cdc/")
        .select("restaurant_id", "op_ts", "op")
    )


@dp.temporary_view()
def restaurants_cdc_stream_v():
    """Streaming view of the restaurant change feed for Auto CDC."""
    return (
        spark.readStream.format("cloudFiles")
        .option("cloudFiles.format", "json")
        .option("cloudFiles.inferColumnTypes", "true")
        .option("cloudFiles.schemaLocation", "/Volumes/hop/raw/checkpoints/restaurants_cdc_schema")
        .option("cloudFiles.schemaEvolutionMode", "addNewColumns")
        .load(f"{LANDING}/restaurants_cdc/")
    )