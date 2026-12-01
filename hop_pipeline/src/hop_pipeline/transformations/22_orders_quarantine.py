"""hop.silver.orders_quarantine — quarantined orders with every rule they break.

order_id (STRING), failed_rules (ARRAY<STRING>) with rule ids Q-A..Q-D.
No quarantined order appears in hop.silver.orders (same base view, disjoint filters).
"""
from pyspark import pipelines as dp
from pyspark.sql import functions as F


@dp.materialized_view()
def orders_quarantine():
    return (
        spark.read.table("orders_base_v")
        .filter(F.size("failed_rules") > 0)
        .select(
            F.col("order_id").cast("string").alias("order_id"),
            F.col("failed_rules").alias("failed_rules"),
        )
    )