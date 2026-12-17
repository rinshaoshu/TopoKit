# -*- coding: utf-8 -*-
"""HydroNetOrder CLI 入口。

用法:
    python run.py                         # 默认 config.yaml
    python run.py -c path/to/my.yaml      # 指定配置
    python run.py --from-step fill        # 断点续跑（从 fill 开始）
    python run.py --dry-run               # 只打印，不执行
"""
import argparse
import os
import sys

_HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, _HERE)

from hydronetorder import Pipeline, STEP_ORDER  # noqa: E402


def main():
    ap = argparse.ArgumentParser(
        description="HydroNetOrder — DEM Strahler 分级河网提取",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="可用步骤: " + ", ".join(STEP_ORDER))
    ap.add_argument("-c", "--config", default=os.path.join(_HERE, "config.yaml"),
                    help="配置文件路径（默认 config.yaml）")
    ap.add_argument("--from-step", default=None,
                    help="断点续跑起点步骤（跳过之前所有步骤）")
    ap.add_argument("--dry-run", action="store_true",
                    help="只打印将执行的步骤，不实际运行")
    args = ap.parse_args()

    p = Pipeline(args.config)
    if args.dry_run:
        p.dry_run()
        return 0
    p.run(from_step=args.from_step)
    return 0


if __name__ == "__main__":
    sys.exit(main())
