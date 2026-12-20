# -*- coding: utf-8 -*-
"""progress — 终端进度条（零依赖，纯 Python）。

用法 1：with 上下文管理器（自动刷新 + 自动结束）
    with Progress(total=100, label="处理中") as pb:
        for i in range(100):
            do_work(i)
            pb.update()

用法 2：手动控制
    pb = Progress(total=len(cells), label="拓扑排序")
    pb.start()
    for c in queue:
        ...
        pb.update()
    pb.finish()

用法 3：GDAL callback 风格（返回一个可调用对象）
    gdal.Polygonize(..., callback=Progress.gdal_cb(total=nrows, label="矢量化"))
"""
import sys
import time


class Progress:
    """ASCII 进度条，\\r 回车覆盖同一行。"""

    def __init__(self, total, label="", width=30, file=None, min_interval=0.05):
        self.total = max(1, int(total))
        self.label = label
        self.width = width
        self.file = file or sys.stderr
        self.min_interval = min_interval   # 秒，太频繁就节流
        self.n = 0
        self._start = None
        self._last_t = 0
        self._last_len = 0
        self._finished = False

    # ---- 手动模式 ----
    def start(self):
        self._start = time.time()
        self._last_t = 0
        self._render(force=True)

    def update(self, n=1):
        self.n += n
        now = time.time()
        if now - self._last_t >= self.min_interval:
            self._render()
            self._last_t = now

    def set_label(self, label):
        self.label = label
        self._render(force=True)

    def reset(self, total=None):
        """重置计数器（阶段切换时用）。"""
        if total is not None:
            self.total = max(1, int(total))
        self.n = 0
        self._start = time.time()
        self._last_t = 0
        self._last_len = 0

    def finish(self):
        self.n = self.total
        self._render(force=True)
        self.file.write("\n")
        self._finished = True

    # ---- with 模式 ----
    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        if not self._finished:
            self.finish()
        return False

    # ---- GDAL callback ----
    @classmethod
    def gdal_cb(cls, total, label="", width=30):
        """返回 GDAL Polygonize/Rasterize 等支持的 callback。

        GDAL callback 签名：cb(complete, message, data)
          complete: 0..1 进度
          message:  描述文本
          data:     透传对象
        """
        pb = cls(total=total, label=label, width=width)
        pb.start()

        def _cb(complete, message, data):
            pb.n = int(complete * pb.total)
            pb._render()
            if complete >= 1.0:
                pb.finish()
            return 1   # 返回 1 继续，0 取消
        _cb.pb = pb
        return _cb

    # ---- 内部 ----
    def _render(self, force=False):
        ratio = min(self.n / self.total, 1.0)
        filled = int(self.width * ratio)
        bar = "█" * filled + "░" * (self.width - filled)
        pct = ratio * 100
        elapsed = time.time() - self._start if self._start else 0
        msg = "%s [%s] %d/%d  %5.1f%%  %.1fs" % (
            self.label, bar, self.n, self.total, pct, elapsed)
        # 用空格补齐之前可能的长行残留
        pad = " " * max(0, self._last_len - len(msg))
        self.file.write("\r%s%s" % (msg, pad))
        self.file.flush()
        self._last_len = len(msg)
