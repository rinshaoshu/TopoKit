# TopoKit

> 通用 DEM 地形分析工具箱 — 从原始高程栅格到 Strahler 分级河网的端到端流水线

## 一句话

给 TopoKit 一张 DEM（SRTM / ALOS / ASTER 都行），它自动完成**投影 → 填洼 → 汇流累积 → 河网提取 → Strahler 分级**五步法，输出一张带河流级别编号的 GeoTIFF。

## 为什么做

传统做法是在 QGIS 里手动点五六个 Processing 算法，参数跨面板抄来抄去，断了只能从头跑。TopoKit 把整条链路做成：

- **可配置** — YAML 一个文件管全部参数
- **可断点续跑** — `--from-step fill` 从崩的那步继续
- **可开关** — 五步随便关哪步
- **纯 CLI** — 不依赖 QGIS Processing，只借 `gdalwarp` 和 `saga_cmd` 两个外部工具

## 工作流程

```
原始 DEM ──▶ [1] warp   投影重采样（自动识别原始 CRS）
         ──▶ [2] fill   填洼（SAGA Wang & Liu）
         ──▶ [3] flow   汇流累积（D8，像元数单位）
         ──▶ [4] channel 河网提取（汇流 > init_value 像元）
         ──▶ [5] strahler Strahler 分级（纯 Python Kahn 拓扑排序）
         ──▶ strahler_order.tif
```

## 快速开始

### 环境依赖

| 依赖 | 作用 | 安装 |
|---|---|---|
| Python ≥ 3.10 | 运行时 | 用 QGIS 自带的即可（它会带 GDAL 和 SAGA） |
| GDAL (`osgeo`) | 栅格读写、投影 | QGIS 3.x 自带 |
| SAGA GIS | 填洼、汇流、河网 | QGIS 3.x 自带，路径自动检测 |
| PyYAML | 读配置 | `pip install pyyaml` |

> 推荐直接装 [QGIS](https://www.qgis.org/) 3.x，它会把 GDAL、SAGA 和 Python 一次性配齐。

### 安装

```powershell
git clone https://github.com/rinshaoshu/TopoKit.git
cd TopoKit
```

### 运行

```powershell
# 1) 编辑 config.yaml，确认输入 DEM 路径、核心参数
notepad config.yaml

# 2) 预览将做什么（不会真跑）
& "C:\Program Files\QGIS 3.44.15\apps\Python312\python.exe" run.py --dry-run

# 3) 正式运行
& "...python.exe" run.py

# 4) 断点续跑 — 假设上一次跑到第 3 步崩了
& "...python.exe" run.py --from-step flow
```

运行完成后输出类似：

```
============================================================
✔ 完成 → D:/output/TopoKit/strahler_order.tif
  warp       3.2s
  fill       5.1s
  flow       8.4s
  channel    2.7s
  strahler   1.3s
  total      20.7s
============================================================
```

## 配置文件

`config.yaml` 分 **6 段**，所有段都可选（除了标注必填的）。

```yaml
params:
  init_value: 1111      # 河网启动阈值（像元数）—— 汇流累积 > 此值才算河道
  minslope: 0.1         # 填洼最小坡度（度）
  resolution_m: 30      # 目标分辨率（米）
  crs: "EPSG:32648"     # 目标投影（UTM 带）

paths:
  input_dem: "../data/dem/srtm30.tif"
  output_order: "../output/TopoKit/strahler_order.tif"
  work_dir: "../output/TopoKit/_work"

steps:
  warp: true        # 投影（auto_warp=true 且输入是 4326 时才实际执行）
  fill: true
  flow: true
  channel: true
  strahler: true

options:
  strahler_backend: local   # local=自实现（推荐）| saga=待实现

env:
  saga_cmd: ""   # 留空=自动从 C:\Program Files\QGIS 3* 查找
  gdalwarp: ""

defaults:
  auto_warp: true
  resample_method: bilinear
  nodata: -32768
  dtype: Int16
  minlen: 5                # 最短河段（像元）
```

### 核心参数速查

| `init_value` | 含义（@30m 像元） |
|---|---|
| 220 | ≈ 0.2 km² |
| 1111 | ≈ 1 km² |
| 5500 | ≈ 5 km² |
| 11000 | ≈ 10 km² |

## Python API

```python
from topokit import Pipeline

p = Pipeline("config.yaml")

# 预览
p.dry_run()

# 运行
ctx = p.run()

# 读取结果
print(ctx["results"]["strahler"]["histogram"])
# {1: 11267, 2: 5774, 3: 2401, 4: 502, 5: 1849}
print(ctx["results"]["strahler"]["max_order"])
# 5
```

## 输出产物

| 文件 | 内容 |
|---|---|
| `strahler_order.tif` | Int16 GeoTIFF，像元值 = Strahler 级别（1..N），非河网 = NoData(-9999) |
| `_work/dem_utm.tif` | 投影重采样后的 DEM |
| `_work/dem_filled.tif` | 填洼后的 DEM |
| `_work/flow_acc.tif` | 汇流累积栅格 |
| `_work/channels.tif` | 河网掩码 |
| `_work/channel_route.tif` | 8 方向流向编码（Strahler 分级核心输入） |

默认 `clean_work=false`，中间文件保留用于追溯。跑完想自动删掉，在 `config.yaml` 设 `clean_work: true`。

## 项目结构

```
TopoKit/
├── run.py                    # CLI 入口
├── config.yaml               # 默认配置
├── topokit/
│   ├── __init__.py
│   ├── pipeline.py           # 执行器（按 STEP_ORDER 串行跑）
│   ├── ctx.py                # 上下文构造 + 配置展平
│   ├── external.py           # gdalwarp / saga_cmd 薄封装
│   ├── strahler_core.py      # Strahler 分级（纯 Python Kahn 拓扑排序）
│   └── steps/
│       ├── warp.py           # [1] 投影重采样
│       ├── fill.py           # [2] 填洼
│       ├── flow.py           # [3] 汇流累积
│       ├── channel.py        # [4] 河网提取
│       └── strahler.py       # [5] Strahler 分级（backend 入口）
└── docs/usage.md
```

## 扩展指南

### 加一个步骤

1. 在 `topokit/steps/` 新建 `my_step.py`，必须导出 `run(ctx)`：
   ```python
   def run(ctx):
       cfg = ctx["cfg"]
       paths = ctx["paths"]
       tools = ctx["tools"]
       # 读上一步产物 paths["xxx"]
       # 做事情
       # 写 ctx["results"]["my_step"] = {...}
   ```
2. 在 `topokit/steps/__init__.py` 的 `STEP_MODULES` 里注册
3. 在 `topokit/ctx.py` 的 `STEP_ORDER` 插入位置
4. 在 `config.yaml` 的 `steps` 段加 `my_step: true`

### 给 Strahler 加 backend

`config.yaml` → `options.strahler_backend`，然后在 `topokit/steps/strahler.py` 里加 `elif backend == "your_backend":`。

### 断点续跑

```powershell
# 假设上次跑到 channel 崩了，修好后：
python run.py --from-step channel
```

跳过的步骤依赖的中间文件必须存在（默认都留在 `_work/` 里）。

## 已知坑

| 问题 | 原因 & 解决 |
|---|---|
| **DEM 边缘截断 warning**（比如 25 个河网像元） | DEM 覆盖范围切过了下游出口，正常现象。要消掉换更大范围的 DEM |
| **SAGA 找不到 DLL** | 自动查找覆盖了 `apps\saga` 和 `bin`。手动装到其他位置时在 `env.saga_cmd` 显式写路径 |
| **gdalwarp 必须设 `-dstnodata`** | 本项目已设 -32768。不设则边缘无效区写成 0，形成"0 米深坑"割裂汇流，实测最大汇流可从百万级跌到几千 |
| **不同 UTM 带会被自动重投影** | 现在用 `SpatialReference.IsSame()` 严格比较，不会像旧版那样把 EPSG:32649 误判成 EPSG:32648 |

## 路线图

- [ ] 纯 Python 重写填洼 / 汇流 / 河网提取（去掉 SAGA 依赖，pip install 即用）
- [ ] Numba JIT 加速 `strahler_core` 拓扑排序
- [ ] 多参数批量灵敏度分析（`init_value` 写数组，一次跑多套）
- [ ] 坡度 / 坡向 / 流域分割模块
- [ ] 日志系统 + 进度条
- [ ] Web UI

## License

MIT
