# -*- coding: utf-8 -*-
"""
TopoKit Web 前端 —— 零依赖（只用标准库）

启动：
    & "C:\\Program Files\\QGIS 3.44.15\\apps\\Python312\\python.exe" web/app.py
然后浏览器打开 http://127.0.0.1:8765
"""
import json
import os
import sys
import threading
import time
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse

_HERE = os.path.dirname(os.path.abspath(__file__))
_ROOT = os.path.dirname(_HERE)
sys.path.insert(0, _ROOT)

from topokit.ctx import build as build_ctx, STEP_ORDER  # noqa: E402

PORT = 8765
LOG_TAIL_MAX = 400  # 内存里保留的日志行数


class Task:
    """全局唯一的运行中任务（简化：同时只跑一个）。"""

    def __init__(self):
        self.lock = threading.Lock()
        self.reset()

    def reset(self):
        self.running = False
        self.step_done = []          # 已完成的 step 名
        self.step_now = None         # 当前 step
        self.started_at = None
        self.finished_at = None
        self.error = None
        self.stats = None            # 跑完后的 stats.json dict
        self.log_buf = []           # list[str]
        self.proc = None            # subprocess.Popen
        self.out_dir = None
        self.output_shp = None
        self.output_tif = None

    def log(self, line):
        with self.lock:
            self.log_buf.append(line)
            if len(self.log_buf) > LOG_TAIL_MAX:
                self.log_buf = self.log_buf[-LOG_TAIL_MAX:]


TASK = Task()


def _sanitize(obj):
    if isinstance(obj, dict):
        return {str(k): _sanitize(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [_sanitize(v) for v in obj]
    if hasattr(obj, "item"):
        try:
            return obj.item()
        except Exception:
            pass
    return obj


def build_config_yaml(params):
    """根据前端表单参数生成 config.yaml 字符串。"""
    out_name = params["out_name"].strip() or "web_output"
    return {
        "params": {
            "init_value": int(params["init_value"]),
            "minslope": float(params["minslope"]),
            "resolution_m": float(params["resolution_m"]),
            "crs": params["crs"].strip(),
        },
        "paths": {
            "input_dem": params["input_dem"],
            "output_order": "output/%s/strahler_order.tif" % out_name,
            "output_shp": "output/%s/strahler_order.shp" % out_name,
            "work_dir": "output/%s/_work" % out_name,
        },
        "steps": {s: True for s in STEP_ORDER},
        "options": {"strahler_backend": "local", "shp_backend": "polygonize"},
        "env": {"saga_cmd": "", "gdalwarp": ""},
        "defaults": {
            "auto_warp": True, "resample_method": "bilinear",
            "nodata": -32768, "dtype": "Int16",
            "init_method": 2, "minlen": 5,
            "flow_method": 0, "flow_unit": 0,
            "clean_work": False, "save_stats": True,
        },
    }


def run_pipeline(params):
    """在独立线程里跑 pipeline，日志流回 TASK。"""
    import yaml
    cfg_dict = build_config_yaml(params)

    cfg_path = os.path.join(_ROOT, "output", "_web_tmp_config.yaml")
    os.makedirs(os.path.dirname(cfg_path), exist_ok=True)
    with open(cfg_path, "w", encoding="utf-8") as f:
        yaml.safe_dump(cfg_dict, f, allow_unicode=True, sort_keys=False)

    TASK.step_done = []
    TASK.step_now = STEP_ORDER[0]
    TASK.started_at = time.strftime("%H:%M:%S")
    TASK.error = None
    TASK.out_dir = os.path.join(_ROOT, "output", params["out_name"].strip() or "web_output")

    def _run():
        try:
            ctx = build_ctx(cfg_path)
            for step in STEP_ORDER:
                TASK.step_now = step
                t0 = time.time()
                TASK.log("==== [%s] ====" % step)
                from topokit.steps import STEP_MODULES
                mod = STEP_MODULES[step]
                try:
                    mod.run(ctx)
                except Exception as e:
                    TASK.log("!! step %s 失败: %s" % (step, e))
                    raise
                TASK.log("---- [%s] 完成, %.1fs" % (step, time.time() - t0))
                TASK.step_done.append(step)
            TASK.step_now = None

            stats_path = os.path.join(TASK.out_dir, "stats.json")
            if os.path.exists(stats_path):
                with open(stats_path, "r", encoding="utf-8") as f:
                    TASK.stats = json.load(f)
            TASK.output_tif = os.path.join(TASK.out_dir, "strahler_order.tif")
            TASK.output_shp = os.path.join(TASK.out_dir, "strahler_order.shp")
            TASK.finished_at = time.strftime("%H:%M:%S")
            TASK.log("==== 全部完成 ====")
        except Exception as e:
            TASK.error = str(e)
            TASK.finished_at = time.strftime("%H:%M:%S")
            TASK.log("!! 错误: %s" % e)
        finally:
            TASK.running = False

    TASK.running = True
    threading.Thread(target=_run, daemon=True).start()


def list_outputs():
    """扫描 output/ 下所有实验目录，读 stats.json。"""
    out_root = os.path.join(_ROOT, "output")
    if not os.path.isdir(out_root):
        return []
    items = []
    for name in sorted(os.listdir(out_root)):
        d = os.path.join(out_root, name)
        if not os.path.isdir(d) or name.startswith("_"):
            continue
        stats_path = os.path.join(d, "stats.json")
        entry = {"name": name, "has_tif": os.path.exists(os.path.join(d, "strahler_order.tif"))}
        if os.path.exists(stats_path):
            try:
                with open(stats_path, "r", encoding="utf-8") as f:
                    s = json.load(f)
                entry["max_order"] = (s.get("results", {}).get("strahler") or {}).get("max_order")
                entry["channel_cells"] = (s.get("results", {}).get("strahler") or {}).get("channel_cells")
                entry["histogram"] = (s.get("results", {}).get("strahler") or {}).get("histogram")
                entry["duration_s"] = s.get("duration_s", {}).get("total")
                entry["init_value"] = (s.get("params") or {}).get("init_value")
            except Exception:
                pass
        items.append(entry)
    return items


class Handler(BaseHTTPRequestHandler):
    def log_message(self, *a):  # 静默默认 stderr 日志
        pass

    def _send(self, code, body, ctype="text/plain; charset=utf-8"):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def _send_json(self, obj, code=200):
        self._send(code, json.dumps(obj, ensure_ascii=False), "application/json; charset=utf-8")

    def do_GET(self):
        p = urlparse(self.path).path
        if p == "/" or p == "/index.html":
            html = open(os.path.join(_HERE, "static", "index.html"), "rb").read()
            self._send(200, html, "text/html; charset=utf-8")
        elif p == "/api/status":
            with TASK.lock:
                self._send_json({
                    "running": TASK.running,
                    "step_done": TASK.step_done,
                    "step_now": TASK.step_now,
                    "step_order": STEP_ORDER,
                    "started_at": TASK.started_at,
                    "finished_at": TASK.finished_at,
                    "error": TASK.error,
                    "stats": TASK.stats,
                    "log_tail": TASK.log_buf[-30:],
                    "out_dir": TASK.out_dir,
                    "output_tif": TASK.output_tif,
                    "output_shp": TASK.output_shp,
                })
        elif p == "/api/outputs":
            self._send_json(list_outputs())
        else:
            self._send(404, "not found")

    def do_POST(self):
        p = urlparse(self.path).path
        if p != "/api/run":
            self._send_json({"error": "not found"}, 404)
            return
        if TASK.running:
            self._send_json({"error": "已有任务在运行，请等待完成"}, 409)
            return
        try:
            length = int(self.headers.get("Content-Length", 0))
            body = self.rfile.read(length).decode("utf-8")
            params = json.loads(body)
            # 基础校验
            if not params.get("input_dem") or not os.path.exists(params["input_dem"]):
                self._send_json({"error": "DEM 文件路径不存在"}, 400)
                return
            run_pipeline(params)
            self._send_json({"ok": True})
        except Exception as e:
            self._send_json({"error": str(e)}, 500)


def main():
    srv = ThreadingHTTPServer(("127.0.0.1", PORT), Handler)
    print("TopoKit Web 已启动: http://127.0.0.1:%d" % PORT)
    print("按 Ctrl+C 停止")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\n已停止")


if __name__ == "__main__":
    main()
