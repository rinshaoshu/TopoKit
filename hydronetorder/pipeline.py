# -*- coding: utf-8 -*-
"""pipeline — HydroNetOrder 执行器。

职责：
1. 读取 config.yaml → 构造 ctx → 查找外部工具
2. 按顺序执行步骤（根据 steps 开关和 from_step 断点）
3. 收集每步结果 + 耗时
4. 打印最终汇总
"""
import os
import sys
import time
import shutil

from . import steps as step_modules
from .ctx import build, discover_tools, STEP_ORDER


class Pipeline:
    def __init__(self, config_path):
        self.config_path = config_path
        self.ctx = build(config_path)
        discover_tools(self.ctx)

    @property
    def steps(self):
        """当前启用的步骤列表（按 STEP_ORDER 过滤）。"""
        enabled = self.ctx["cfg"].get("steps", {})
        return [name for name in STEP_ORDER if enabled.get(name, True)]

    def dry_run(self):
        cfg = self.ctx["cfg"]
        print("=" * 60)
        print("HydroNetOrder — 准备运行")
        print("  config: %s" % self.config_path)
        print("  输入:   %s" % self.ctx["paths"]["input_dem"])
        print("  输出:   %s" % self.ctx["paths"]["output_order"])
        print("  工作:   %s" % self.ctx["paths"]["work_dir"])
        print("  saga_cmd: %s" % self.ctx["tools"]["saga_cmd"])
        print("  gdalwarp: %s" % self.ctx["tools"]["gdalwarp"])
        print("-" * 60)
        print("核心参数:")
        for k in ("init_value", "minslope", "resolution_m", "crs"):
            print("  %s = %s" % (k, cfg.get(k)))
        print("-" * 60)
        print("将执行的步骤（%d 步）:" % len(self.steps))
        for i, name in enumerate(self.steps, 1):
            print("  [%d] %s" % (i, name))
        print("=" * 60)

    def run(self, from_step=None):
        self.dry_run()

        # 断点：跳过 from_step 之前的（前提是 ctx.results 里已有对应结果或中间文件已存在）
        start_idx = 0
        if from_step:
            if from_step not in STEP_ORDER:
                raise SystemExit("未知步骤名: %s（可选: %s）" % (from_step, ", ".join(STEP_ORDER)))
            start_idx = STEP_ORDER.index(from_step)

        total_start = time.time()
        step_durations = {}

        for i, name in enumerate(STEP_ORDER):
            if i < start_idx:
                print("[SKIP] %s（断点续跑起点之后）" % name)
                continue
            if name not in self.steps:
                print("[OFF]  %s（config steps 关闭）" % name)
                continue

            mod = step_modules.STEP_MODULES[name]
            t0 = time.time()
            try:
                mod.run(self.ctx)
            except Exception as e:
                print("\n✖ 步骤 %s 失败: %s" % (name, e))
                raise
            step_durations[name] = time.time() - t0

        # 收尾
        if self.ctx["cfg"].get("clean_work", False):
            shutil.rmtree(self.ctx["paths"]["work_dir"], ignore_errors=True)

        total = time.time() - total_start
        print("\n" + "=" * 60)
        print("✔ 完成 → %s" % self.ctx["paths"]["output_order"])
        for name, dt in step_durations.items():
            print("  %-10s %.1fs" % (name, dt))
        print("  total      %.1fs" % total)
        print("=" * 60)

        return self.ctx


def main_entrypoint(config_path):
    return Pipeline(config_path).run()
