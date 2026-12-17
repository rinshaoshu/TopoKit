# -*- coding: utf-8 -*-
"""Step 3: 汇流累积（SAGA Flow Accumulation Top-Down，模块 0，D8）。"""
from osgeo import gdal
from .. import external


def run(ctx):
    paths = ctx["paths"]
    tools = ctx["tools"]
    src = paths["dem_filled"]
    dst = paths["flow_acc"]
    print("[3/5] 汇流累积 → flow_acc.tif  (D8, 像元数)")
    external.saga_flow_acc(src, dst, saga_cmd=tools["saga_cmd"], env=tools["env"])

    ds = gdal.Open(dst)
    band = ds.GetRasterBand(1)
    arr = band.ReadAsArray()
    w, h = ds.RasterXSize, ds.RasterYSize
    ds = None
    arr = arr[arr > 0]
    mx = float(arr.max()) if arr.size > 0 else 0.0
    print("      ✓ %d×%d, max=%.0f 像元" % (h, w, mx))
    ctx["results"]["flow"] = {"h": h, "w": w, "max": mx}
