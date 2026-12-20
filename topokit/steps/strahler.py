# -*- coding: utf-8 -*-
"""Step 5: Strahler 分级。

Backend 选择（config.yaml → options.strahler_backend）：
- local:  默认。strahler_core 自实现（纯 NumPy，Kahn 拓扑排序），对 CHNLROUTE 分级。
- saga:   未来扩展。saga_cmd ta_channels 6，对整幅 DEM 分级（与阈值无关，口径不同）。
"""
from .. import strahler_core
from ..progress import Progress


def _run_local(ctx):
    pb = Progress(total=100, label="Strahler 分级", width=30)
    info = strahler_core.run(ctx["paths"]["channel_route"],
                             ctx["paths"]["output_order"],
                             progress=pb)
    ctx["results"]["strahler"] = info
    return info


def run(ctx):
    cfg = ctx["cfg"]
    backend = cfg.get("options", {}).get("strahler_backend", "local")

    print("[5/5] Strahler 分级 → %s  (backend=%s)"
          % (cfg["output_order"], backend))

    if backend == "local":
        info = _run_local(ctx)
    elif backend == "saga":
        raise NotImplementedError("strahler_backend=saga 尚未实现（需传 dem_filled.tif，口径为整幅 DEM 分级）")
    else:
        raise ValueError("未知 strahler_backend: %s" % backend)

    print("      ✓ 最高级=%d, 河网像元=%d" % (info["max_order"], info["channel_cells"]))
    print("      histogram: %s" % info["histogram"])
    if info["broken"]:
        print("      ⚠ 警告: %d 个河网像元的下游不在栅格内（DEM 边缘截断）" % info["broken"])
