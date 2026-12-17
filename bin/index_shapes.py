#!/usr/bin/env python3
"""Rewrite the polygon shapes of a SpatialData store as spatially indexed GeoParquet 1.1.

Rows are Hilbert-sorted and written in small row groups with a `covering` bbox column,
so a reader can fetch only the row groups that intersect a region, e.g. over HTTP range
requests in a browser. The file stays a regular GeoParquet: geopandas and spatialdata
read back the same shapes, with the same index, in a different row order.
"""

import sys
from pathlib import Path

import geopandas as gpd
import pandas as pd

MIN_ROW_GROUP_ROWS = 4096
MAX_ROW_GROUPS = 256

for path in Path(sys.argv[1]).glob("shapes/*/shapes.parquet"):
    gdf = gpd.read_parquet(path)
    if gdf.empty or not gdf.geom_type.dropna().isin(["Polygon", "MultiPolygon"]).all():
        continue

    # hilbert_distance rejects empty and missing geometries: keep them, at the end
    drawable = ~(gdf.is_empty | gdf.geometry.isna())
    order = gdf.geometry[drawable].hilbert_distance().argsort()
    gdf = pd.concat([gdf[drawable].iloc[order], gdf[~drawable]])

    # Written beside the original, then renamed over it, so a concurrent reader sees one file or the other
    indexed = path.with_suffix(".indexed")
    gdf.to_parquet(
        indexed,
        write_covering_bbox=True,
        schema_version="1.1.0",
        compression="zstd",
        row_group_size=max(MIN_ROW_GROUP_ROWS, len(gdf) // MAX_ROW_GROUPS),
    )
    indexed.replace(path)
