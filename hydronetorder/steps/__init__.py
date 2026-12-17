# -*- coding: utf-8 -*-
"""steps — HydroNetOrder 流水线步骤。

每个 step 模块必须导出 run(ctx) 函数。
"""
from . import warp, fill, flow, channel, strahler

STEP_MODULES = {
    "warp": warp,
    "fill": fill,
    "flow": flow,
    "channel": channel,
    "strahler": strahler,
}
