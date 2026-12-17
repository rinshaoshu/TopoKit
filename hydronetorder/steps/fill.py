# -*- coding: utf-8 -*-
"""Step 2: 填洼（SAGA Fill Sinks Wang & Liu，模块 4）。"""
import os
from osgeo import gdal
from .. import external


def run(ctx):
    cfg = ctx["cfg"]
    paths = ctx["paths"]
    tools = ctx["tools"]
    minslope = cfg["minslope"]

    dem = paths["dem_for_analysis"]
    dst = paths["dem_filled"]
    print("[2/5] 填洼 → dem_filled.tif  (minslope=%s)" % minslope)
    external.saga_fill(dem, dst, minslope=minslope, saga_cmd=tools["saga_cmd"], env=tools["env"])

    ds = gdal.Open(dst)
    w, h = ds.RasterXSize, ds.RasterYSize
    ds = None
    print("      ✓ %d×%d" % (h, w))
    ctx["results"]["fill"] = {"h": h, "w": w, "minslope": minslope}
