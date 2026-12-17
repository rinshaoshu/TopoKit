# HydroNetOrder 使用指南

> DEM → Strahler 分级河网栅格的端到端流水线。纯 Python + GDAL + SAGA，不依赖 QGIS Processing。

## 快速开始

```powershell
# 1) 首次使用，确认配置文件（config.yaml）里的核心参数
#    init_value, minslope, resolution_m, crs

# 2) 运行（用 QGIS 自带 Python，因为系统 Python 通常缺 GDAL/SAGA）
& "C:\Program Files\QGIS 3.44.15\apps\Python312\python.exe" run.py

# 3) 指定其他配置文件
& "...\python.exe" run.py -c D:\project\my_config.yaml

# 4) 只打印将做什么，不执行
& "...\python.exe" run.py --dry-run

# 5) 断点续跑（从 fill 步开始，跳过 warp）
& "...\python.exe" run.py --from-step fill
```

运行结束打印每步耗时、直方图、警告。最终产物写 `config.yaml` 里 `paths.output_order` 指定的位置。

## 产物

| 文件 | 内容 |
| --- | --- |
| 最终 `strahler_order.tif` | Int16 GeoTIFF，像元值=Strahler 级别（1..N），非河网=NoData=-9999 |
| 中间 `_work/` | dem_utm.tif / dem_filled.tif / flow_acc.tif / channels.tif / channel_route.tif |

默认 `defaults.clean_work=false`，中间文件保留用于追溯。

## 配置文件详解

`config.yaml` 分 **6 段**。所有段都可选（除了标注必填的），缺失时用默认值。

### ★★★ `params` — 核心参数（必填）

| 键 | 默认 | 含义 |
| --- | --- | --- |
| `init_value` | 1111 | **河网启动阈值**（像元数）。汇流累积 > 此值才算河道。@30m：220≈0.2km² / 1111≈1km² / 5500≈5km² / 11000≈10km² |
| `minslope` | 0.1 | **填洼最小坡度**（度）。防止填平区平坦导致流向不确定 |
| `resolution_m` | 30 | **目标分辨率**（米）。投影重采样后像元大小 |
| `crs` | EPSG:32648 | **目标投影 CRS**。研究区所在的 UTM 带 |

### ★★★ `paths` — 路径（必填）

| 键 | 默认 | 说明 |
| --- | --- | --- |
| `input_dem` | `../data/dem/srtm30.tif` | 输入 DEM（支持 EPSG:4326 或已投影 UTM） |
| `output_order` | `../output/HydroNetOrder/strahler_order.tif` | 最终输出路径 |
| `work_dir` | `../output/HydroNetOrder/_work` | 中间栅格目录 |

### ★★★ `steps` — 步骤开关

```yaml
steps:
  warp: true      # 投影（auto_warp=true 且输入是 4326 时才实际执行）
  fill: true
  flow: true
  channel: true
  strahler: true
```

设 `false` 跳过对应步骤。注意：`fill` 依赖 `warp` 的产物，若跳 warp 且填 true，需确保 input_dem 已是 UTM 投影。

### ★★ `options` — 业务逻辑

| 键 | 默认 | 说明 |
| --- | --- | --- |
| `strahler_backend` | `local` | Strahler 分级实现。`local` = 自实现（推荐，对 CHNLROUTE 分级，与 init_value 严格一致）。`saga` = 整幅 DEM 分级（待实现，口径不同） |

### ★ `env` — 外部工具路径

留空自动查找（`C:\Program Files\QGIS 3*`）。找不到时在这里手动填：

```yaml
env:
  saga_cmd: "C:/Program Files/QGIS 3.44.15/apps/saga/saga_cmd.exe"
  gdalwarp: "C:/Program Files/QGIS 3.44.15/bin/gdalwarp.exe"
```

### ★ `defaults` — 其他算法参数（一般不改）

| 键 | 默认 | 含义 |
| --- | --- | --- |
| `auto_warp` | true | 输入是 4326 则自动投影 |
| `resample_method` | bilinear | 投影重采样方法 |
| `nodata` | -32768 | 投影边缘无效像元标记 |
| `dtype` | Int16 | 投影输出数据类型 |
| `init_method` | 2 | 河网判定：2 = Greater than |
| `minlen` | 5 | 最短河段（像元） |
| `flow_method` | 0 | D8 |
| `flow_unit` | 0 | 像元数 |
| `clean_work` | false | 跑完是否删 work_dir |

### 平铺配置（向后兼容）

也支持不带段头的旧格式：

```yaml
init_value: 1111
minslope: 0.1
resolution_m: 30
crs: "EPSG:32648"
input_dem: "../data/dem/srtm30.tif"
output_order: "../output/HydroNetOrder/strahler_order.tif"
work_dir: "../output/HydroNetOrder/_work"
```

## 流水线与插件对应

| 步骤 | 插件/算法 | 关键参数 |
| --- | --- | --- |
| 1. 投影 | `gdalwarp`（GDAL） | `-t_srs, -tr, -r, -dstnodata, -ot` |
| 2. 填洼 | saga_cmd `ta_preprocessor 4`（Fill Sinks Wang & Liu） | `MINSLOPE` |
| 3. 汇流 | saga_cmd `ta_hydrology 0`（Flow Accumulation Top-Down） | `METHOD=0 (D8), FLOW_UNIT=0` |
| 4. 河网 | saga_cmd `ta_channels 0`（Channel Network） | **`INIT_VALUE`**, `MINLEN=5` |
| 5. Strahler | 自实现 Kahn 拓扑排序（`strahler_core.py`） | 无参数（确定性算法） |

## Python API（前端/批处理调用）

```python
from hydronetorder import Pipeline

p = Pipeline("config.yaml")
# 预览
p.dry_run()

# 运行
ctx = p.run()

# 结果
print(ctx["results"]["strahler"]["histogram"])
# {1: 11267, 2: 5774, 3: 2401, 4: 502, 5: 1849}
```

## 扩展指南

### 加一步

在 `hydronetorder/steps/` 加 `my_new_step.py`：

```python
def run(ctx):
    cfg = ctx["cfg"]
    paths = ctx["paths"]
    tools = ctx["tools"]
    print("[N/5] 新步骤 ...")
    # 做事情...
    ctx["results"]["my_new_step"] = {"info": "..."}
```

然后：
1. 在 `steps/__init__.py` 的 `STEP_MODULES` 注册
2. 在 `ctx.py` 的 `STEP_ORDER` 插入位置
3. 在 `config.yaml` 的 `steps` 段加 `my_new_step: true`

### 给 Strahler 加新 backend

在 `steps/strahler.py` 里：

```python
elif backend == "my_new_backend":
    # 实现
    pass
```

config.yaml 的 `options.strahler_backend` 就能选了。

### 断点续跑

中间文件都在 `work_dir/`。如果上一次跑到第 3 步 `flow` 崩了，修好后：

```powershell
python run.py --from-step flow
```

会跳过 warp/fill，从 flow 继续。注意：跳过的步骤依赖的中间文件必须存在且有效。

## 已知坑

1. **DEM 边缘截断 warning**（25 个河网像元）— DEM 覆盖范围刚好切过某些下游出口，正常，不影响分级分布。要消掉需要换更大范围的 DEM。
2. **SAGA 找不到 DLL** — 自动查找覆盖了 `apps\saga` 和 `bin`；若手动装到其他位置，在 `env.saga_cmd` 显式写。
3. **gdalwarp 必须设 `-dstnodata`** — 本脚本已设成 -32768。不设则边缘无效区写成 0，形成"0 米深坑"割裂汇流，实测最大汇流可从百万级跌到几千。
