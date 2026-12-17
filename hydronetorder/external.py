# -*- coding: utf-8 -*-
"""external — 外部 CLI 薄封装（gdalwarp / saga_cmd）。"""
import os
import subprocess
import glob


def find_qgis():
    """在常见位置查找 QGIS 安装路径。返回 {qgis_root, saga_cmd, gdalwarp}。"""
    candidates = [
        r"C:\Program Files\QGIS 3.44.15",
        r"C:\Program Files\QGIS 3.40",
        r"C:\Program Files\QGIS 3.34",
        r"C:\Program Files\QGIS 3.28",
    ]
    candidates += glob.glob(r"C:\Program Files\QGIS 3*")
    for root in candidates:
        saga = os.path.join(root, "apps", "saga", "saga_cmd.exe")
        gdal = os.path.join(root, "bin", "gdalwarp.exe")
        if os.path.exists(saga) and os.path.exists(gdal):
            return {"qgis_root": root, "saga_cmd": saga, "gdalwarp": gdal}
    saga = _which("saga_cmd.exe")
    gdal = _which("gdalwarp.exe")
    if saga and gdal:
        return {"qgis_root": None, "saga_cmd": saga, "gdalwarp": gdal}
    raise RuntimeError(
        "未找到 QGIS 安装路径。请在 config.yaml 的 saga_cmd / gdalwarp 显式填写。"
    )


def _which(name):
    for p in os.environ.get("PATH", "").split(os.pathsep):
        full = os.path.join(p, name)
        if os.path.exists(full):
            return full
    return None


def saga_env(qgis_root):
    env = os.environ.copy()
    if not qgis_root:
        return env
    for sub in (r"apps\saga", r"apps\saga\dlls", r"bin"):
        p = os.path.join(qgis_root, sub)
        if os.path.isdir(p) and p not in env.get("PATH", ""):
            env["PATH"] = p + os.pathsep + env.get("PATH", "")
    for key, sub in (("GDAL_DATA", r"share\gdal"), ("PROJ_LIB", r"share\proj")):
        p = os.path.join(qgis_root, sub)
        if os.path.isdir(p) and not env.get(key):
            env[key] = p
    return env


# ---- 具体命令封装 ----

def gdal_warp(src, dst, *, t_srs, tr, r, dstnodata, ot, gdalwarp):
    cmd = [gdalwarp,
           "-t_srs", t_srs,
           "-tr", str(tr[0]), str(tr[1]),
           "-r", r,
           "-of", "GTiff", "-co", "COMPRESS=LZW",
           "-dstnodata", str(dstnodata), "-ot", ot,
           "-overwrite", src, dst]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("gdalwarp failed:\n%s\n%s" % (r.stdout, r.stderr))
    return cmd


def saga_fill(dem, out, *, minslope, saga_cmd, env):
    cmd = [saga_cmd, "ta_preprocessor", "4",
           "-ELEV=%s" % dem, "-FILLED=%s" % out, "-MINSLOPE=%s" % minslope]
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("saga fill failed:\n%s\n%s" % (r.stdout, r.stderr))
    return cmd


def saga_flow_acc(dem, out, *, saga_cmd, env):
    cmd = [saga_cmd, "ta_hydrology", "0",
           "-ELEVATION=%s" % dem, "-METHOD=0", "-FLOW_UNIT=0", "-FLOW=%s" % out]
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("saga flow_acc failed:\n%s\n%s" % (r.stdout, r.stderr))
    return cmd


def saga_channel_network(dem, flow, channels, route, *, init_value, minlen, saga_cmd, env):
    cmd = [saga_cmd, "ta_channels", "0",
           "-ELEVATION=%s" % dem, "-INIT_GRID=%s" % flow,
           "-INIT_METHOD=2", "-INIT_VALUE=%s" % init_value, "-MINLEN=%s" % minlen,
           "-CHNLNTWRK=%s" % channels, "-CHNLROUTE=%s" % route]
    r = subprocess.run(cmd, env=env, capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("saga channel_network failed:\n%s\n%s" % (r.stdout, r.stderr))
    return cmd
