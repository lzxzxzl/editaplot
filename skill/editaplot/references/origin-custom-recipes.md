# Origin 2024 SR1 定制绘图速查与避坑手册（跨工具通用）

本手册汇总了本机 **Windows x64 + Origin 2024 SR1 (`10.1.0.178`)** 上已经通过真实出图、OPJU 重开与视觉验收的定制绘图写法，适用于超出 `editaplot` 内置标准模板的场景（如 DSC 切线阴影 + 双 Y 轴插图、等比例 Nyquist 实测+拟合图、双 Y 轴曲线、多图层局部放大、以及基于已有 `.opju` 换数据微调）。

> **核心提速与两阶段原则**：
> 1. **阶段一（Python/Matplotlib 快速定稿）**：无论现成模板还是全新复杂版式，默认先只用 Python（`matplotlib`）快速出预览图并微调至用户满意（绝不提前启动 Origin），且只使用 Origin 可原生复现的元素与精确物理参数（cm、轴框比例、HEX 配色、字号、线宽、刻度、图例位置）。
> 2. **阶段二（单次独立 Origin 进程原生复现）**：用户确认定稿后，在已确认受影响的 Origin 2024 SR1 上不要走“COM 建草稿 + 第二次独立进程重开导出”的双重冷启动。先确保连通门禁已过，再直接用 `scripts/launch_standalone_worker.py` 启动**单个独立 Origin 内嵌 Python 进程**，对照阶段一定稿的 Matplotlib 预览图与同一份配置，一趟完成建表、绘图、原生文字编辑回读测试、保存重开校验，并**仅导出用户指定的格式**（如只导 `PNG`），最后把 Origin 成品 PNG 与 Matplotlib 预览图并排核对。

---

## 1. 通用架构与高频避坑清单

| 常见坑 | 错误写法（会失败或出白图/异常） | 本机 Origin 2024 SR1 已验证正确写法 |
|---|---|---|
| **内嵌 Python 依赖** | 在独立 Origin worker 中 `import pandas / numpy`（Origin 内嵌 Python 未预装，会在启动前静默报错卡住） | 独立 Origin worker **只导入 Python 标准库**（`csv`, `json`, `math`, `hashlib`, `pathlib`）+ `originpro`，用 `csv.DictReader` + `ws.from_list(...)` 写表 |
| **页面物理尺寸** | `graph.set_float("width", 7.874)`（会变成 0.01 英寸白图） | `op.lt_exec('page.updatetoprinter=0;page.kar=0;page.autosize=0;')` 后用 `graph.obj.PutWidth(w_cm/2.54); graph.obj.PutHeight(h_cm/2.54)`，或 `page.width=(w_in)*page.resx; page.height=(h_in)*page.resy; doc -uw;` |
| **图层百分比几何** | 未设 `unit=1` 直接写 `left/width` | `layer.activate(); op.lt_exec('layer.unit=1;layer.fixed=1;layer.factor=1;');` 再设 `left/top/width/height`（单位 `%`），并用 `layer.get_float(...)` 回读 |
| **新建可命名原生文本** | `layer.add_label(...)`（Origin 2024 内嵌版 `originpro` **没有** `add_label` 方法，会报 `AttributeError`） | 统一使用 LabTalk 创建再通过 `layer.label` 赋值：`layer.activate(); layer.obj.LT_execute('label -n MyName "tmp";'); lbl = layer.label("MyName"); lbl.text = rich_text`（外部与内嵌版通用） |
| **数据坐标定位文字 (`attach=2`)** | 在同一次命令里先写 `attach=2; x=...`（居中文字会留在图层正中） | 先设 `font/fsize/attach=2/halign/rotate`，执行 `doc -uw;`，**之后再单独设** `Name.x=...; Name.y=...;`（左对齐用 `x+Name.dx/2`，右对齐用 `x-Name.dx/2`） |
| **原生粗体 / 上下标 / 希腊字母** | 仅设 `bold=1` 有时不生效；误用 Matplotlib `$...$` | 用 Origin 富文本转义：粗体 `\b(...)`、斜体 `\i(...)`、下标 `\-(...)`、上标 `\+(...)`、欧姆 `\g(W)`；°C / Δ / − / ρ / τ 可直接用 Unicode（Arial 原生支持） |
| **有限长度箭头** | `draw -n A -l -v x;`（`-v` 会画通天竖线） | `draw -n A -l {x1, y1, x2, y2}; A.attach=2; A.arrowendshape=2; A.arrowendwidth=5; A.arrowendlength=7;` |
| **曲线与基线间透明阴影** | `set __fl -pfm 3;`（暗色渐变）；`set -l 0` / `-p2fm 0`（崩溃） | `p_low.set_cmd("-w 0"); p_base.set_cmd("-w 0"); p_low.set_fill_area(above=code, type=9, below=code);` + `range __fl=...; set __fl -pfm 0; set __fl -pfp 0; set __fl -p2fp 0;` + `layer.set_float(f"plot{idx}.transparency", 82.0)` |
| **柱状图逐根独立上色** | `add_plot(..., type="c")`（可能不显示）或单列多色易变黑 | 为每根柱子建独立列（其余行填 `nan`，保持共同 X 间距），分别用 `plotxy iy:=[Book]Sheet!(A,E) plot:=203 ogl:=[Graph]2!;` 绘制，每条设 `-w 0 -vg <gap>`、`set __b -pfb <code>; set __b -pfp 0; set __b -c <code>;` |
| **图例无边框透明背景** | 留着默认黑框白底图例；或在内嵌版调用 `th.SetValue(...)`（`CPyTreeNode` 无此方法） | 用 `\l(1) 标签` 关联真实曲线索引，直接用 LabTalk 设 `Legend.frame=0; Legend.background=0; Legend.halign=0; Legend.showframe=0;`（外部与内嵌版通用） |
| **成对 X/Y 严格校验防错位** | `try: xs.append(float(sx)); ys.append(float(sy)) except ValueError: continue`（当 X 合法而 Y 无效时，X 已被写入而 Y 被跳过，导致后续全部数据错位！） | 先分别把 `xv = float(sx)` 与 `yv = float(sy)` 都转完并校验 `math.isfinite`，确认都合法后再一起 `append`；双空（曲线长短不同）正常跳过；单边为空或含非数字/`NaN`/`Inf` 立即报错并指明文件、曲线、CSV 行号和原值 |
| **预览与正式图共用配置** | 预览临时现写 Matplotlib 脚本、正式出图另配一套参数（耗时且易走样） | 用同一份 `worker-config.json` 先跑 `scripts/templates/preview_from_config.py` 出预览图并校验数据；用户确认后直接把同一份配置交给 `launch_standalone_worker.py` 出正式图 |
| **默认模板多余占位符** | 新建图层残留 `%(?X)`、`%(?Y)`、`Legend` | 遍历 `("Legend", "legend", "XT", "YR", "xt", "yr")` 显式移除或隐藏 |

---

## 2. 四类高频科研图的标准拼装方式

### A. DSC 堆叠曲线 + 切线/基线/阴影 + 左下角双 Y 轴柱状插图
- **现成单进程模板**：`scripts/templates/dsc_stacked_inset_worker.py`
- **图层结构**：
  - `Layer 1`：主 DSC 面板（X 向内双轴刻度 `x.ticks=5; x2.ticks=5`，Y 闭框无刻度 `y.showAxes=3; y.ticks=0; y.showLabels=0`）。
  - 绘图 Z 顺序（从底到顶）：`0 °C` 竖向点线 → 3 组峰面积阴影（`type=9`, `-pfm 0 -pfp 0`, `transparency=82`）→ 3 条虚线基线 & 3 条虚线切线 → 3 条主实线（直接绑定原始曲线工作簿）→ 引线/峰位短虚线 → 白底光晕+实心 `T_onset` 圆点。
  - `Layer 2`：左下角白底插图（`layer.color=color(white)`），3 个独立 `plotxy plot:=203` 柱状系列（无边框、精确配色），左 Y 轴为 $\Delta H_{\mathrm{m}}$。
  - `Layer 3`：与 `Layer 2` 完全同框的透明叠加层（`layer.color=0`），仅显示右轴 `y.showAxes=2; y2.ticks=5; y2.showlabel=1`，上限按物理换算常数（如纯冰熔融焓 `333.5 J/g` → `hm_ylim / 3.335`）与左轴精确联动。

### B. Nyquist 阻抗图（等物理比例 + 局部放大图 / 实测散点 + 拟合线）
- **现成单进程模板**：`scripts/templates/nyquist_equal_aspect_worker.py`
- **关键核验公式（1 Ω 物理长度相等）**：
  ```python
  ratio = (
      graph.obj.GetWidth() * layer.get_float("width") / (x_to - x_from)
  ) / (
      graph.obj.GetHeight() * layer.get_float("height") / (y_to - y_from)
  )
  assert abs(ratio - 1.0) < 0.002  # 偏差 < 0.2%
  ```
- **实测散点 + 连续拟合线**：
  - 拟合线 `type=200`（实线），实测点 `type=201`（散点，圆点 `symbol_kind=2` 或空心圆 `-kf 1` + `-cse/-csf`），同条件共用精确 HEX 颜色；
  - 图例使用 `\l(<plot_idx>) <label>` 直接引用真实绘图对象，双击可编辑。

### C. 同图层双 Y 轴曲线（无需新建 Layer 3）
当左右 Y 轴都是折线/散点（非独立柱图）时，可在同一图层启用独立右轴：
```python
gl.set_int("y.IndivScale", 1)
p_right = gl.add_plot(ws, colx=x_col, coly=y_col, type=200)
p_right.set_cmd("-ay 2")  # 绑定到右 Y 轴
gl.set_float("y2.from", y2_from)
gl.set_float("y2.to", y2_to)
gl.set_float("y2.inc", y2_inc)
gl.set_int("y2.ticks", 5)  # 向内刻度；向外为 1
gl.set_int("y2.showlabel", 1)
gl.set_int("y2.label.show", 1)
gl.lt_exec('label -yr "Right axis";')
```

### D. 多组 XY 曲线图（拉伸/压缩应力-应变、多组循环对比等 Origin 三行表头 CSV）
- **现成单进程模板**：`scripts/templates/multi_xy_curves_worker.py`
- **同配置预览脚本**：`scripts/templates/preview_from_config.py`（直接读取同一份 `worker-config.json`，复用严格成对 X/Y 校验，且自动拒绝向源数据目录写入）
- **批量提速**：同一批同版式的多份 CSV（如 Fig4b 拉伸 + Fig4c 压缩）放进同一份 `worker-config.json` 的 `jobs` 数组，一次预览 + 一次 Origin 启动全部出完。
- **典型工作流（2 轮出预览，确认后 2 轮出正式图）**：
  1. **第 1 轮（一键校验+建配置+出预览）**：运行 `preview_from_config.py --auto-multi-xy --task-dir <workspace>/<任务名> --csv <csv1> [<csv2> ...] --stage-dir <Artifact Directory Path>`（`outputMode: "full"`），一趟完成严格成对校验、写入 `worker-config.json`、生成预览图与展示副本，并自动拦截写入源数据目录；
  2. **第 2 轮（肉眼核预览 + 输出计划）**：打开预览图核对图例、刻度与数据范围（若有遮挡或细节偏差，改 `worker-config.json` 后 `--config` 复出），确认无误后直接提交预览图和绘图计划（含输出目录与待生成文件清单），**等待用户确认**；
  3. **用户确认后（正式出图 + 验收）**：运行 `launch_standalone_worker.py --worker scripts/templates/multi_xy_curves_worker.py --config <task_dir>/worker-config.json` 一趟产出可编辑 `.opju` + `.png`，并肉眼核对最终 PNG 后交付。

### E. 已有参考 `.opju` 换数据 / 局部微调（最快，通常 1–2 分钟）
如果用户直接提供了现成参考 `.opju`（只需换数据、改数值或去刻度）：
1. 用 `scripts/launch_standalone_worker.py` 启动独立 Origin 内嵌 Python；
2. `op.open(str(source_opju), readonly=True, asksave=False)` 打开原工程（绝不覆盖源文件）；
3. 仅更新工作表对应列/单元格（`sheet.from_list` / `sheet.from_list2`）或微调指定标签/刻度；
4. 断言页面尺寸与图层几何未意外漂移，保存到新 `.opju`，重新 `op.open` 校验数据与文本回读；
5. 按用户需求只导出 `PNG`（`graph.save_fig(path, width=width_px)` 或 `expgraph -sw type:=png ...`）。

---

## 3. 单进程独立 Origin 导出要求

使用 `scripts/launch_standalone_worker.py` 运行定制 worker 时，worker 内必须包含以下最小验收闭环：
1. 校验 `verify_launch_receipt(config_path)` 且 `assert not op.oext`（确认运行在受管独立 Origin 内嵌 Python，绝不误操作用户已打开的 Origin）；
2. 保留原始只读输入数据工作表，前后核对源文件 SHA-256 未被修改；
3. 对至少一个原生文字对象做 `编辑 → 回读 → 还原` 测试；
4. `op.save(result_opju)` 后执行 `op.new(asksave=False)` 再 `op.open(result_opju)` 重开核验工作表与图层范围一致；
5. 按 `export_formats`（默认 `["png"]`，用户明确要时可含 `"pdf"`, `"tif"`）导出图片并检查文件非空，最后仅关闭本进程 `op.lt_exec("doc -s;exit;")`；
6. 导出结束后由 Antigravity 实际打开最终 PNG 与参考图逐项视觉对比。
