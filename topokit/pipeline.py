# -*- coding: utf-8 -*-
"""pipeline — TopoKit 执行器。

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
import json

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
        print("TopoKit — 准备运行")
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

        # 写 stats.json（默认开启，config save_stats: false 可关）
        save_stats = self.ctx["cfg"].get("save_stats", True)
        if save_stats:
            self._save_stats(total, step_durations)

        # 打印
        print("\n" + "=" * 60)
        print("✔ 完成 → %s" % self.ctx["paths"]["output_order"])
        for name, dt in step_durations.items():
            print("  %-10s %.1fs" % (name, dt))
        print("  total      %.1fs" % total)
        if save_stats:
            print("  stats      %s" % os.path.join(
                os.path.dirname(self.ctx["paths"]["output_order"]), "stats.json"))
        print("=" * 60)

        return self.ctx

    def _save_stats(self, total, step_durations):
        """把 ctx['results'] + 耗时 + 核心参数 落成 stats.json。"""
        out_dir = os.path.dirname(os.path.abspath(self.ctx["paths"]["output_order"]))
        os.makedirs(out_dir, exist_ok=True)
        stats_path = os.path.join(out_dir, "stats.json")

        cfg = self.ctx["cfg"]
        payload = {
            "input_dem": os.path.abspath(self.ctx["paths"]["input_dem"]),
            "output_order": os.path.abspath(self.ctx["paths"]["output_order"]),
            "output_shp": os.path.abspath(self.ctx["paths"].get("output_shp", "")),
            "params": {
                "init_value": cfg.get("init_value"),
                "minslope": cfg.get("minslope"),
                "resolution_m": cfg.get("resolution_m"),
                "crs": cfg.get("crs"),
                "nodata": cfg.get("nodata"),
                "minlen": cfg.get("minlen"),
                "strahler_backend": cfg.get("options", {}).get("strahler_backend"),
                "shp_backend": cfg.get("options", {}).get("shp_backend"),
            },
            "duration_s": {
                **{k: round(v, 3) for k, v in step_durations.items()},
                "total": round(total, 3),
            },
            "results": self.ctx.get("results", {}),
        }

        # 递归清理 JSON 不兼容类型（numpy.int64 → int, ...）
        _sanitize(payload)

        with open(stats_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, indent=2, ensure_ascii=False)


def _sanitize(obj):
    """把 JSON 不兼容类型转成原生 Python。"""
    if isinstance(obj, dict):
        for k, v in obj.items():
            obj[k] = _sanitize(v)
        return obj
    if isinstance(obj, (list, tuple)):
        return [_sanitize(x) for x in obj]
    # numpy 数值类型 → Python 原生
    for mod in ("numpy",):
        try:
            import importlib
            np = importlib.import_module(mod)
            if isinstance(obj, (np.integer,)):
                return int(obj)
            if isinstance(obj, (np.floating,)):
                return float(obj)
            if isinstance(obj, np.ndarray):
                return [_sanitize(x) for x in obj.tolist()]
        except Exception:
            pass
    return obj


def main_entrypoint(config_path):
    return Pipeline(config_path).run()
