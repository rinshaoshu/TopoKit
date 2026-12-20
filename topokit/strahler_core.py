# -*- coding: utf-8 -*-
"""strahler_core — Strahler 分级算法（纯函数，无外部依赖）。

Kahn 拓扑排序（上游→下游），逐像元按 Strahler 规则算级：
    无上游 = 1；否则取上游最大级别 m，若 m 出现 >=2 次则 m+1，否则 m。
"""
import time
import numpy as np
from osgeo import gdal

# SAGA D8 方向编码
_OFFSETS = {
    1: (-1, 1), 2: (0, 1), 3: (1, 1), 4: (1, 0),
    5: (1, -1), 6: (0, -1), 7: (-1, -1), 8: (-1, 0),
}


def _read_route(path):
    ds = gdal.Open(path)
    if ds is None:
        raise RuntimeError("无法读取流向栅格: %s" % path)
    arr = ds.GetRasterBand(1).ReadAsArray()
    return arr, ds


def compute(route_arr, progress=None):
    """纯计算：输入 CHNLROUTE numpy array，返回 (order_array, info_dict)。

    progress — 可选的 Progress 实例（topokit.progress.Progress）。
      传入时显示进度；None 时静默。strahler_core 不强制依赖 progress 模块。
    """
    h, w = route_arr.shape
    cells = [(y, x) for y in range(h) for x in range(w)
             if route_arr[y, x] == route_arr[y, x] and int(route_arr[y, x]) in _OFFSETS]
    cellset = set(cells)
    if not cells:
        raise RuntimeError("流向栅格中没有 1..8 的河网像元")

    N = len(cells)

    # ---- 阶段 1：构建 down / up ----
    if progress is not None:
        progress.set_label("Strahler 拓扑构建")
        progress.reset(N)
    down = {}
    broken = 0
    for y, x in cells:
        dy, dx = _OFFSETS[int(route_arr[y, x])]
        ny, nx = y + dy, x + dx
        if (ny, nx) in cellset:
            down[(y, x)] = (ny, nx)
        else:
            down[(y, x)] = None
            if 0 <= ny < h and 0 <= nx < w:
                broken += 1
        if progress is not None:
            progress.update()

    up = {c: [] for c in cells}
    for c, d in down.items():
        if d is not None:
            up[d].append(c)

    # ---- 阶段 2：Kahn 拓扑排序 ----
    if progress is not None:
        progress.set_label("Strahler 分级排序")
        progress.reset(N)
    indeg = {c: len(up[c]) for c in cells}
    order_map = {}
    queue = [c for c in cells if indeg[c] == 0]
    for c in queue:
        order_map[c] = 1
    head = 0
    while head < len(queue):
        c = queue[head]
        head += 1
        d = down[c]
        if d is None:
            continue
        indeg[d] -= 1
        if indeg[d] == 0:
            uo = [order_map[u] for u in up[d]]
            m = max(uo)
            order_map[d] = m + 1 if uo.count(m) >= 2 else m
            queue.append(d)
        if progress is not None:
            progress.update()

    if head != len(cells):
        raise RuntimeError("河网流向存在环（%d/%d 已处理）" % (head, len(cells)))

    if progress is not None:
        progress.finish()

    out = np.full((h, w), -9999, dtype=np.int16)
    for (y, x), o in order_map.items():
        out[y, x] = o

    vals, cnt = np.unique(out[out > 0], return_counts=True)
    hist = {int(v): int(c) for v, c in zip(vals, cnt)}

    return out, {
        "max_order": max(order_map.values()),
        "channel_cells": len(order_map),
        "histogram": hist,
        "broken": broken,
    }


def run(route_tif, out_tif, progress=None):
    """完整流程：读 CHNLROUTE → 算级 → 写 GeoTIFF。"""
    route_arr, ds = _read_route(route_tif)
    out_arr, info = compute(route_arr, progress=progress)

    drv = gdal.GetDriverByName("GTiff")
    od = drv.Create(out_tif, ds.RasterXSize, ds.RasterYSize, 1, gdal.GDT_Int16,
                    ["COMPRESS=LZW"])
    od.SetGeoTransform(ds.GetGeoTransform())
    od.SetProjection(ds.GetProjection())
    band = od.GetRasterBand(1)
    band.SetNoDataValue(-9999)
    band.WriteArray(out_arr)
    od.FlushCache()
    od = None
    return info
