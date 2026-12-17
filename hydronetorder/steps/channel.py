# -*- coding: utf-8 -*-
"""Step 4: 河网提取（SAGA Channel Network，模块 0）。"""
from osgeo import gdal
from .. import external


def run(ctx):
    cfg = ctx["cfg"]
    paths = ctx["paths"]
    tools = ctx["tools"]

    dem = paths["dem_filled"]
    flow = paths["flow_acc"]
    ch = paths["channels"]
    rt = paths["channel_route"]
    init_value = cfg["init_value"]
    minlen = cfg["minlen"]

    print("[4/5] 河网提取 → channels.tif + channel_route.tif  (init_value=%s, minlen=%s)"
          % (init_value, minlen))
    external.saga_channel_network(dem, flow, ch, rt,
                                   init_value=init_value, minlen=minlen,
                                   saga_cmd=tools["saga_cmd"], env=tools["env"])

    ds = gdal.Open(ch)
    w, h = ds.RasterXSize, ds.RasterYSize
    ds = None
    rt_ds = gdal.Open(rt)
    rt_band = rt_ds.GetRasterBand(1)
    rt_arr = rt_band.ReadAsArray()
    rt_ds = None
    channel_cells = int(((rt_arr >= 1) & (rt_arr <= 8)).sum())
    print("      ✓ %d×%d, 河网像元=%d" % (h, w, channel_cells))
    ctx["results"]["channel"] = {"h": h, "w": w, "channel_cells": channel_cells,
                                  "init_value": init_value}
