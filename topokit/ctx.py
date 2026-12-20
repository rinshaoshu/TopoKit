# -*- coding: utf-8 -*-
"""ctx — Pipeline 上下文。

ctx 是一个 dict，在所有步骤之间传递。每步读 ctx["cfg"] / ctx["paths"] / ctx["tools"]，
写 ctx["results"][step_name]。

config.yaml 支持两种结构：
  平铺版（向后兼容）：直接写 init_value: 1111, input_dem: xxx
  分层版（新，推荐）：params / paths / steps / options / env / defaults 各段

build() 会把分层版展平到 cfg 顶层，step 函数里 cfg["init_value"] 统一可用。
"""
import os


STEP_ORDER = ["warp", "fill", "flow", "channel", "strahler", "shp"]

# 关键 key：从分层段展平到 cfg 顶层
_CORE_KEYS = ("init_value", "minslope", "resolution_m", "crs")
_DEFAULT_KEYS = ("auto_warp", "resample_method", "nodata", "dtype",
                 "init_method", "minlen", "flow_method", "flow_unit", "clean_work")


def _resolve(p, base_dir):
    if p is None:
        return None
    p = os.path.expandvars(os.path.expanduser(p))
    if os.path.isabs(p):
        return p
    return os.path.normpath(os.path.join(base_dir, p))


def _flatten(cfg):
    """把分层配置展平到 cfg 顶层，step 函数统一用 cfg[key] 读取。"""
    if not isinstance(cfg, dict):
        raise SystemExit("config.yaml 必须是 dict")

    # paths 段
    paths_sec = cfg.get("paths") or {}
    for k in ("input_dem", "output_order", "output_shp", "work_dir"):
        if k in paths_sec and k not in cfg:
            cfg[k] = paths_sec[k]

    # params 段（核心参数）
    params = cfg.get("params") or {}
    for k in _CORE_KEYS:
        if k in params and k not in cfg:
            cfg[k] = params[k]

    # defaults 段（算法参数）
    defaults = cfg.get("defaults") or {}
    for k in _DEFAULT_KEYS:
        if k in defaults and k not in cfg:
            cfg[k] = defaults[k]

    # options 段
    opts = cfg.get("options") or {}
    if "strahler_backend" not in cfg:
        cfg["strahler_backend"] = opts.get("strahler_backend", "local")

    # env 段
    env_sec = cfg.get("env") or {}
    for k in ("saga_cmd", "gdalwarp"):
        if k in env_sec and k not in cfg:
            cfg[k] = env_sec[k]

    # steps 段（开关）
    cfg["_steps_section"] = cfg.get("steps") or {}

    return cfg


def build(config_path):
    """读配置 + 展平 + 解析路径 + 构造 ctx。"""
    try:
        import yaml
    except ImportError:
        raise SystemExit("缺少 PyYAML：pip install pyyaml")

    base_dir = os.path.dirname(os.path.abspath(config_path))
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    cfg = _flatten(cfg)

    # 必填字段检查（output_shp 可选，没配也能跑 shp 步骤）
    for k in ("input_dem", "output_order", "work_dir"):
        if k not in cfg:
            raise SystemExit("config.yaml 缺少必要字段: %s" % k)
    for k in _CORE_KEYS:
        if k not in cfg:
            raise SystemExit("config.yaml 缺少核心参数 %s（params 段或顶层均可）" % k)

    base_dir = os.path.dirname(os.path.abspath(config_path))
    work_dir = _resolve(cfg["work_dir"], base_dir)
    out_order = _resolve(cfg["output_order"], base_dir)
    out_shp_cfg = cfg.get("output_shp")
    out_shp = _resolve(out_shp_cfg, base_dir) if out_shp_cfg else os.path.join(
        os.path.dirname(out_order), "strahler_order.shp")

    paths = {
        "input_dem": _resolve(cfg["input_dem"], base_dir),
        "output_order": out_order,
        "output_shp": out_shp,
        "work_dir": work_dir,
        "dem_utm": os.path.join(work_dir, "dem_utm.tif"),
        "dem_filled": os.path.join(work_dir, "dem_filled.tif"),
        "flow_acc": os.path.join(work_dir, "flow_acc.tif"),
        "channels": os.path.join(work_dir, "channels.tif"),
        "channel_route": os.path.join(work_dir, "channel_route.tif"),
    }

    if not os.path.exists(paths["input_dem"]):
        raise SystemExit("error: 输入 DEM 不存在: %s" % paths["input_dem"])

    os.makedirs(paths["work_dir"], exist_ok=True)
    os.makedirs(os.path.dirname(os.path.abspath(paths["output_order"])), exist_ok=True)

    return {
        "cfg": cfg,
        "cfg_path": config_path,
        "base_dir": base_dir,
        "paths": paths,
        "tools": {},
        "results": {},
    }


def discover_tools(ctx):
    from . import external
    auto = external.find_qgis()
    saga_cmd = ctx["cfg"].get("saga_cmd") or auto["saga_cmd"]
    gdalwarp = ctx["cfg"].get("gdalwarp") or auto["gdalwarp"]
    env = external.saga_env(auto["qgis_root"])
    ctx["tools"] = {"saga_cmd": saga_cmd, "gdalwarp": gdalwarp, "env": env}
    return ctx
