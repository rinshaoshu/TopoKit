# -*- coding: utf-8 -*-
"""Step 6: Shapefile 矢量化。

把 strahler_order.tif 栅格转为 Shapefile 多边形（每个 Strahler 级别的
连续河段 = 一个 polygon，属性带 strahler 级别）。

后端选择（config.yaml → options.shp_backend）：
- polygonize: 默认。GDAL gdal.Polygonize 矢量化，零额外依赖。
"""
import os
from osgeo import gdal, ogr, osr


def _run_polygonize(ctx):
    src_tif = ctx["paths"]["output_order"]
    out_shp = ctx["paths"]["output_shp"]

    if not os.path.exists(src_tif):
        raise RuntimeError("找不到 Strahler 栅格: %s（strahler 步骤可能未跑）" % src_tif)

    # 读源栅格
    src_ds = gdal.Open(src_tif)
    if src_ds is None:
        raise RuntimeError("无法打开 Strahler 栅格: %s" % src_tif)
    src_band = src_ds.GetRasterBand(1)
    nodata = src_band.GetNoDataValue()
    ncols, nrows = src_ds.RasterXSize, src_ds.RasterYSize
    wkt = src_ds.GetProjection()

    # 删除已存在的 SHP（否则 driver.CreateDataSource 会报"已存在"）
    drv = ogr.GetDriverByName("ESRI Shapefile")
    if os.path.exists(out_shp):
        drv.DeleteDataSource(out_shp)

    # 创建 SHP datasource + layer
    out_dir = os.path.dirname(os.path.abspath(out_shp))
    os.makedirs(out_dir, exist_ok=True)
    ds = drv.CreateDataSource(out_shp)
    if ds is None:
        raise RuntimeError("无法创建 Shapefile: %s" % out_shp)

    srs = osr.SpatialReference()
    if wkt:
        srs.ImportFromWkt(wkt)

    layer = ds.CreateLayer("strahler_order", srs=srs, geom_type=ogr.wkbPolygon)
    field_def = ogr.FieldDefn("strahler", ogr.OFTInteger)
    layer.CreateField(field_def)
    field_idx = layer.GetLayerDefn().GetFieldIndex("strahler")

    # Polygonize: 相同级别、相邻的像元自动合并为一个 polygon
    # mask = src_band 自身 — 但 GDAL 默认 NoData 不会被排除，
    # 这里传 maskBand=None 然后在后处理里删 NoData 多边形
    # 实际上 gdal.Polygonize 会把 NoData 值也当成有效值，所以后处理过滤
    gdal.Polygonize(src_band, None, layer, field_idx, [], callback=None)

    # 过滤：删掉 strahler = nodata（-9999）的 polygon
    layer.SetAttributeFilter("strahler <> %s" % int(nodata))
    keep = [f for f in layer]
    layer.ResetReading()

    # 清空旧 features，重写过滤后的
    for f in layer:
        layer.DeleteFeature(f.GetFID())
    for f in keep:
        layer.CreateFeature(f)

    feat_count = layer.GetFeatureCount()

    # 统计：每个级别有多少个 polygon
    layer.ResetReading()
    hist = {}
    for f in layer:
        v = f.GetFieldAsInteger(field_idx)
        hist[v] = hist.get(v, 0) + 1
    layer.ResetReading()

    ds = None   # 强制 flush
    src_ds = None

    print("      ✓ %d 个 polygon" % feat_count)
    print("      各级别块数: %s" % hist)

    return {
        "shp": out_shp,
        "polygons": feat_count,
        "histogram": hist,
        "ncols": ncols, "nrows": nrows,
    }


def run(ctx):
    cfg = ctx["cfg"]
    backend = cfg.get("options", {}).get("shp_backend", "polygonize")
    out_shp = ctx["paths"]["output_shp"]

    print("[6/6] Shapefile 矢量化 → %s  (backend=%s)" % (out_shp, backend))

    if backend == "polygonize":
        info = _run_polygonize(ctx)
    else:
        raise ValueError("未知 shp_backend: %s" % backend)

    ctx["results"]["shp"] = info
