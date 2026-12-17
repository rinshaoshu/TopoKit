# -*- coding: utf-8 -*-
"""Step 1: 投影重采样（gdalwarp）。

判断逻辑：
- 如果 auto_warp=false，跳过。
- 如果输入 CRS 已是目标 CRS（UTM + 同带号），跳过。
- 否则执行投影到 dem_utm.tif。
"""
import os
from osgeo import gdal, osr
from .. import external


def _is_utm_same_band(src_path, target_crs):
    ds = gdal.Open(src_path)
    if ds is None:
        return False
    src_wkt = ds.GetProjection()
    ds = None
    src = osr.SpatialReference()
    src.ImportFromWkt(src_wkt)
    if not src.IsProjected():
        return False
    src_code = src.GetAuthorityCode(None)
    return target_crs.upper() == ("EPSG:" + src_code) or ("UTM" in target_crs.upper() and src_code and src_code.isdigit())


def run(ctx):
    cfg = ctx["cfg"]
    paths = ctx["paths"]
    tools = ctx["tools"]
    p = cfg.get("params", cfg)  # 兼容旧平铺配置

    src = paths["input_dem"]
    dst = paths["dem_utm"]

    do_warp = cfg.get("auto_warp", True) and not _is_utm_same_band(src, cfg["crs"])
    if not do_warp:
        print("[1/5] 投影 — 跳过（auto_warp=false 或输入已是目标 CRS）")
        ctx["results"]["warp"] = {"skipped": True}
        ctx["paths"]["dem_for_analysis"] = src
        return

    t_srs = cfg["crs"]
    tr = (cfg["resolution_m"], cfg["resolution_m"])
    r = cfg["resample_method"]
    nd = cfg["nodata"]
    ot = cfg["dtype"]
    print("[1/5] 投影 → dem_utm.tif  (t_srs=%s, tr=%dx%dm, nodata=%s)" % (t_srs, tr[0], tr[1], nd))
    external.gdal_warp(src, dst, t_srs=t_srs, tr=tr, r=r, dstnodata=nd, ot=ot, gdalwarp=tools["gdalwarp"])

    ds = gdal.Open(dst)
    w, h = ds.RasterXSize, ds.RasterYSize
    ds = None
    print("      ✓ %d×%d" % (h, w))
    ctx["results"]["warp"] = {"skipped": False, "h": h, "w": w}
    ctx["paths"]["dem_for_analysis"] = dst
