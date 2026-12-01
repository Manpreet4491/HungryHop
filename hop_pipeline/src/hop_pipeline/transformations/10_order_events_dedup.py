"""hop.silver.order_events_dedup — one row per event_id, columns of the bronze table.

Deduplication is stateful across pipeline updates: a rerun never re-adds rows.
"""
from pyspark import pipelines as dp


@dp.table()
def order_events_dedup():
    return (
        spark.readStream.table("hop.bronze.order_events")
        .dropDuplicates(["event_id"])
    )