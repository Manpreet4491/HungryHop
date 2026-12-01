"""hop.silver.dim_restaurant_scd2 — SCD2 history of restaurants.

Auto CDC over the out-of-order restaurants_cdc feed, sequenced by op_ts,
stored as SCD Type 2 (__START_AT / __END_AT). op DELETE ends the current version.
"""
from pyspark import pipelines as dp
from pyspark.sql.functions import expr


dp.create_streaming_table(name="dim_restaurant_scd2")


dp.create_auto_cdc_flow(
    target="dim_restaurant_scd2",
    source="restaurants_cdc_stream_v",
    keys=["restaurant_id"],
    sequence_by="op_ts",
    apply_as_deletes=expr("op = 'DELETE'"),
    except_column_list=["op"],
    stored_as_scd_type=2,
)