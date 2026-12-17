# -*- coding: utf-8 -*-
"""Step 1: 投影重采样（gdalwarp）。

判断逻辑：
- 自动读取输入 DEM 的原始 CRS（支持 EPSG 编号 / WKT / PROJ4 字符串）。
- 用 GDAL SpatialReference.IsSame() 严格比较输入 CRS 与目标 CRS：
    * 完全一致 → 跳过（无需重投影）。
    * 不一致  → 执行 gdalwarp 到目标 CRS。
- 如果 auto_warp=false，跳过（尊重用户手动关闭）。
- 如果输入 DEM 未定义投影，报错退出。
"""
from osgeo import gdal, osr
from .. import external


def _read_crs_info(path):
    """返回 (src_srs, src_label)。未定义投影时返回 (None, None)。"""
    ds = gdal.Open(path)
    if ds is None:
        raise RuntimeError("无法打开输入 DEM: %s" % path)
    wkt = ds.GetProjection()
    ds = None
    if not wkt:
        return None, None
    srs = osr.SpatialReference()
    srs.ImportFromWkt(wkt)
    label = srs.GetAuthorityCode(None) or "(无 EPSG 编号)"
    kind = "投影坐标" if srs.IsProjected() else "地理坐标"
    return srs, "EPSG:%s (%s)" % (label, kind)


def _parse_target(target_crs):
    """把 config 的 crs 字符串（EPSG:xxxx / WKT / PROJ4）转成 SpatialReference。"""
    srs = osr.SpatialReference()
    t = target_crs.strip()
    if t.upper().startswith("EPSG:"):
        srs.ImportFromEPSG(int(t.split(":", 1)[1]))
    elif t.startswith("+"):
        srs.ImportFromProj4(t)
    else:
        srs.ImportFromWkt(t)
    return srs


def run(ctx):
    cfg = ctx["cfg"]
    paths = ctx["paths"]
    tools = ctx["tools"]

    src = paths["input_dem"]
    dst = paths["dem_utm"]
    t_srs_str = cfg["crs"]

    # ---- 自动识别原始 CRS ----
    src_srs, src_label = _read_crs_info(src)
    if src_srs is None:
        raise RuntimeError(
            "输入 DEM 未定义投影: %s\n"
            "请先用 gdal_translate / Define Projection 给文件写入 CRS 元数据。" % src
        )
    tgt_srs = _parse_target(t_srs_str)

    # ---- 判断是否需要 warp ----
    auto_warp = cfg.get("auto_warp", True)
    same_crs = bool(src_srs.IsSame(tgt_srs))
    print("[1/5] 投影 — 原始 %s → 目标 %s" % (src_label, t_srs_str))

    if not auto_warp:
        print("      跳过（auto_warp=false，尊重用户配置）")
    elif same_crs:
        print("      跳过（输入 CRS 与目标 CRS 完全一致，无需重投影）")
    else:
        print("      执行 gdalwarp → dem_utm.tif  (tr=%dx%dm, nodata=%s)"
              % (cfg["resolution_m"], cfg["resolution_m"], cfg["nodata"]))
        external.gdal_warp(src, dst, t_srs=t_srs_str,
                           tr=(cfg["resolution_m"], cfg["resolution_m"]),
                           r=cfg["resample_method"],
                           dstnodata=cfg["nodata"], ot=cfg["dtype"],
                           gdalwarp=tools["gdalwarp"])
        ds = gdal.Open(dst)
        w, h = ds.RasterXSize, ds.RasterYSize
        ds = None
        print("      ✓ %d×%d" % (h, w))
        ctx["results"]["warp"] = {
            "skipped": False, "h": h, "w": w,
            "src_crs": src_label, "tgt_crs": t_srs_str,
        }
        ctx["paths"]["dem_for_analysis"] = dst
        return

    # 跳过分支
    ctx["results"]["warp"] = {"skipped": True, "src_crs": src_label,
                              "tgt_crs": t_srs_str}
    ctx["paths"]["dem_for_analysis"] = src
