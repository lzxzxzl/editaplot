---
name: editaplot
description: Find reviewed example figures and CSV templates offline, or analyze local scientific CSV, TXT, XLS, or XLSX data; recommend publication-informed charts and Chinese scientific palettes; freeze a reproducible plan; and automate editable figures through a callable local Origin/OriginPro installation on physical Windows 10/11 x64. Use for beginner “drop in a file and draw it” requests; XPS, XRD, XAS, PL/TRPL, DSC, NMR, FTIR/IR, UV-Vis, electrochemistry, medical/AI evidence, distribution, relationship, error-bar, bar, stacked, pie, Sankey, radar, heatmap, or verified 3D workflows; project-local Python setup; palette selection; and OPJU/PNG/PDF/TIF verification. Do not use on macOS, Linux, WSL, Wine/CrossOver, Parallels, or other VMs; to install or modify Origin; to redistribute reference images; or to claim an unverified Origin route.
---

# EditaPlot

Turn a scientific question and a read-only table into an auditable, editable Origin figure. Keep
the beginner experience conversational; use the deterministic engine for inspection, planning,
rendering, exporting, and readback.

## 跨工具通用规范：按用户的参考图作图

从当前已加载的本技能目录调用同目录的 `editaplot.cmd`（无论宿主是 Antigravity、Codex、Claude Code、Cursor、Gemini CLI、Windsurf 还是其他支持 `SKILL.md` 标准的 AI 代理，均自动以当前技能所在目录为准，不写死特定宿主路径）。
本目录内的 `references/` 和 `scripts/` 与入口配套。详细文档中提到的视觉判断、数据映射和验收均由当前活跃代理完成，执行权限按当前宿主的机制申请。

当用户说“用这组数据，按这张图画”时：

1. 实际打开用户指定的参考图，再结合数据列和单位说明要复现的特征。如果只有文件名而看不到图，
   先解决图像读取。`reference-inspect` 只验证文件，无法代替看图。
2. 在原有 `reference-review` 和用户确认步骤中，一并对齐影响观感的几项：绘图区宽高比、
   两轴方向和尺度、点或线、颜色、字体层级和图例位置。区分页面比例和轴框比例。
   对 Nyquist 图尤其要区分“保持两轴每 Ω 的物理长度相等”和“纵轴放大以看清弧形”。
   结合实际数据定范围，保留所有应展示的点。读不清的数值标为估计或待定。
3. “照参考图”已表达参考近似模式的偏好，直接提一套最接近的可执行方案，与原有
   科学语义和参考确认一起说明。保留各自所需的确认与哈希。模板能复现哪些、哪些会明显偏离，
   以当前渲染器能力为准；有关键偏差时在绘制前说明并让用户选择。
   将比较要点放在工作记录里，严格的引擎 JSON 只使用其支持的字段。
4. 导出后实际打开最终 PNG，与原参考并排或交替核对上述要点，在 OPJU 中核查数据绑定和轴范围。
   要求等比例时，用轴框的实际宽高分别除以两轴显示跨度来比较单位长度。
   能在已确认方案内纠正的偏差就修正并复查。若模板无法达到关键要求，说清具体差异。
   不能看到最终图时说明视觉核对尚未完成。Origin 2024 SR1 本机文字导出按下方说明执行。

## 默认两阶段工作流、输出位置与提速规范（跨工具、跨电脑可移植）

1. **输出位置固定走“当前工作环境”，源数据目录永远严格只读**：
   - **禁止向原始数据所在文件夹写入任何内容**（包括预览图、计划文件、中间配置、临时运行目录、OPJU 和导出图片），也绝不修改源数据文件。
   - **默认输出到当前工作环境（当前打开的工作目录 / Workspace）**：在当前工作目录下新建本次绘图的独立任务子文件夹（如 `<当前工作目录>/<任务名>/`，内分 `preview/` 与 `output/`），不把某台电脑的固定路径写死在技能里，便于迁移到其他电脑直接使用。
   - 若当前对话**尚未打开任何工作目录**，且用户也没有指定输出位置，则**必须先向用户确认本次要输出到哪个本地工作目录**（不要擅自写回源数据目录，也不要默认塞进隐藏系统目录）；若用户当次临时指定了其他目录，以当次指定为准。
2. **默认采用“两阶段工作流：Python（Matplotlib）预览定稿 → Origin 原生复现”**：
   - 除非用户当次明确表示“跳过预览，直接出 Origin 正式图”，否则每次接到绘图或改图请求，**默认全部先在阶段一用 Python（`matplotlib`）出预览图与绘图计划**，无需用户反复提醒：
     - **阶段一：Python（`matplotlib`）快速出预览 + 反复微调（绝不提前启动 Origin）**
       1. **只读严格成对校验数据**：读取原始表格并成对校验 X/Y 数值；一旦发现某行缺失半边、非数字或 `NaN`/`Inf`，立刻停止并准确告知“哪个文件、哪组曲线、第几行、原值是什么”，绝不默默跳过导致后续数据错位。
       2. **用 Python（`matplotlib`）生成预览图（写入 `<任务目录>/preview/`）**：
          - 已有单进程模板的图型（如拉伸、压缩、循环曲线、Nyquist 等）直接走 `scripts/templates/preview_from_config.py`（多曲线三行表头 CSV 用 `--auto-multi-xy` 一键完成校验 + 生成 `worker-config.json` + Matplotlib 预览 + 复制展示图），与后续 Origin 共用同一份配置文件；
          - 全新或复杂版式（如带切线阴影+插图的 DSC、双 Y 轴、多子图布局等）在 `<任务目录>/preview/` 下编写干净的 `matplotlib` 预览脚本快速出图，并同步落盘一份清晰的样式规格（页面物理尺寸 cm、轴框比例、坐标范围与主刻度、配色 HEX、线宽 pt、字号、图例与标注位置），方便用户多轮快速微调。
       3. **Origin 可复现性护栏（避免“预览好看、Origin 复现走样”）**：阶段一用 Matplotlib 画预览时，**只使用 Origin 可原生复现的元素**——白底、Arial 字体、明确物理尺寸（cm）与轴框比例、精确 HEX 配色、标准实/虚线、散点、柱状、单区透明填充、规则插图、无框/有框图例、原生文字与常见上下标/希腊字母；**禁止使用 Origin 难以原生复现的 Matplotlib 专属特效**（如复杂渐变压纹、路径滤镜、非标 LaTeX 宏、不规则嵌套画布）。
       4. **向用户展示预览图与简明绘图计划并等待确认**：计划中必须明确列出：(a) 识别到的数据列、分组与视觉方案；(b) **准备输出到哪个具体目录**；(c) **将新建或修改哪些具体文件**（如 `.opju`、`.png` 等），并确认不会修改源数据目录。在用户确认定稿前，**绝不启动 Origin**。
     - **阶段二：用户确认定稿后 → 启动 Origin 原生复现并对照验收**
       1. 等用户对 Matplotlib 预览图微调满意并确认计划后，才启动一次独立 Origin 进程，**严格对照定稿的 Matplotlib 预览图与同一份配置参数**，在 Origin 中重建为**原生可编辑 `.opju`** 并导出高清图（严禁把 Matplotlib 位图贴进 Origin 冒充可编辑图，也禁止将文字转轮廓）。
       2. **防文字上横线硬红线（Origin 2024 / `10.1.x` 必看）**：只要检测到本机 Origin 为 **Origin 2024（`10.1.x`，包括 SR1 `10.1.0.178`）** 或使用自定义脚本绘图，**禁止通过外部 COM（`originpro` 外部连接模式）做最终保存与导出**（外部 COM 导出会触发 Origin 2024 已知渲染缺陷，导致坐标轴标题、图例和标注文字上方全部多出异常横线/overbar）。
          - 定制/脚本绘图：一律通过 `scripts/launch_standalone_worker.py` 在独立 Origin 进程的内嵌 Python 中一步建图并导出；
          - 内置 `editaplot.cmd render` 标准模板（底层默认走 COM）：若本机为 Origin 2024（`10.1.x`）或成图出现任何文字上横线，交付前**必须**紧接着通过 `scripts/launch_standalone_export.py` 在独立 Origin 进程中重新保存并导出干净图片（详见 [native-text-rendering](references/native-text-rendering.md)）。
       3. 导出后必须完成三项核验：(a) 原生文字“编辑—回读—还原”测试；(b) 保存并重新打开 `.opju` 校验数据绑定与轴范围；(c) **将 Origin 成品 PNG 与阶段一定稿的 Matplotlib 预览 PNG 并排肉眼比对，并逐一检查所有坐标轴标题、图例、曲线标签与峰位标注上方是否出现异常横线（overbar）**；如发现横线，视觉验收判定为不通过，必须改用独立进程重导，严禁交付带横线的成图或把文字转曲隐藏。确保版式、配色、刻度、图例与标注高度一致后再交付；若存在受 Origin 限制的细微差异，如实说明。
     - **可选轻量结案分支**：若用户在阶段一看完 Matplotlib 预览图已完全满意，且**明确说明“不需要 `.opju` 可编辑源文件，只要高清静态图即可”**，则可按用户要求的分辨率与格式（如 600 DPI PNG / PDF / SVG）直接用 Matplotlib 导出到 `output/` 结案，并明确告知本次未生成 `.opju`（严禁将纯 Matplotlib 导出冒充为 Origin 成果）。
3. **预览与正式图共用同一份设置，合并轮次提速**：
   - 对于已有模板的多曲线图型（如拉伸、压缩、循环曲线等 Origin 三行表头 CSV），直接用**一条命令**运行 `scripts/templates/preview_from_config.py --auto-multi-xy --task-dir <当前工作目录>/<任务名> --csv <csv1> [<csv2> ...]`（如宿主有独立展示/附件目录可附加 `--stage-dir <展示目录>`；并确保完整读取命令标准输出），**一轮完成**“严格成对校验 + 自动生成 `worker-config.json` + Matplotlib 预览渲染 + 复制展示图”。
   - 紧接着在**下一轮**肉眼打开全部预览图检查（如发现图例遮挡曲线或刻度需微调，直接修改 `worker-config.json` 重跑 `--config`），无误后与绘图计划一并展示给用户确认；**不要拆成多次碎步回合，也不要为了单独打勾进度清单多发空回合**。
   - 用户提出微调时只改同一份 `worker-config.json`（或阶段一 Matplotlib 脚本与样式规格）重出预览；确认定稿后，Origin 直接沿用**同一份配置与预览基准**复现正式图。
4. **附件直读，禁止绕路解析文本**：用户通过聊天附件上传 CSV/Excel/图片时，第一时间直接读取宿主暴露的附件文件或用户指定的本地原始路径；不要写脚本从对话日志中重新提取粘贴文本。
5. **先查速查表与现成定制模板，减少试错轮次**：当用户需求超出内置标准模板能力时，先阅读 [origin-custom-recipes](references/origin-custom-recipes.md)，优先直接复用 `scripts/templates/` 下已验证的单进程模板换数据微调，不要从零盲试 LabTalk 语法。
6. **Origin 2024（`10.1.x`）与定制图走“单次独立进程直建直出”，根除文字上横线**：在完成一次连通门禁（`origin-smoke`）后，针对 Origin 2024（`10.1.x`，包括已复现上横线缺陷的 Origin 2024 SR1 `10.1.0.178`）或任何定制绘图，**一律使用 `scripts/launch_standalone_worker.py` 启动单个独立 Origin 进程**，在其内嵌 Python 中一步完成建表、绘图、原生文字“编辑—回读—还原”测试、保存重开校验与导出；切勿先用外部 COM 脚本导出草图或直接交付 COM 导出图。若使用了内置 `editaplot.cmd render`（COM），随后立即调用 `scripts/launch_standalone_export.py` 完成独立进程重导。
7. **按需导出格式并精简轮次**：若用户明确指定输出格式（例如“只要 opju 和 png”），定制单进程脚本只导出用户要求的格式，不额外耗时导出未请求的 PDF/TIF；探测命令与同文件编辑尽量合并执行，减少无谓往返。

## Native text must remain directly editable

Use native Origin text for titles, axis titles, legends and annotations, and keep tick labels on
their axes. Do not substitute visible glyph outlines/images plus hidden text for editable labels
unless the user explicitly requests outlines. Include a text edit/readback test in verification.

**Mandatory Origin 2024 (`10.1.x`) overbar guardrail**: External COM (`originpro` external mode)
exports on Origin 2024 / 2024 SR1 (verified on build `10.1.0.178`, `@V=10.100178`) are known to
trigger an Origin renderer bug that draws unwanted horizontal overbars above plain native text
(axis titles, legends, peak labels, and annotations). Before final export on **any** Origin 2024
(`10.1.x`) installation, or whenever plain native text acquires unwanted overbars on any build,
read [native-text-rendering](references/native-text-rendering.md) and **never deliver external-COM
exported images**:
- For custom/scripted figures, build, save, verify, and export directly inside a dedicated
  standalone Origin process via `scripts/launch_standalone_worker.py`.
- For built-in `editaplot.cmd render` templates (which run over COM), perform the final native-text
  save/export in a dedicated standalone Origin process via `scripts/launch_standalone_export.py`
  immediately after render/smoke.
A passing COM smoke does **not** prove clean text rendering. Always inspect every text object in
the final PNG for unwanted overbars before delivery. Keep the same data, template and approval
gates, then verify the new OPJU, requested image/document exports, and visual result.

## Choose the entry point

- For a gallery or example request, use the installed launcher with `gallery --query "<topic>"`
  or `gallery --template-id <id>`. Show a few distinct matches in the user's language. Link each
  original PNG, its synthetic CSV and its input template. Some templates contain example rows.
  Explain what to replace and check signs and units. Browsing requires no user table or Origin session.
- If the user wants to plot their own data, treat a gallery pick as an expression of intent.
  Inspect the actual table and confirm its scientific meaning before planning or rendering.
  For a request to inspect only, stop after explaining the columns and uncertainties.

## Design for the intended comparison

- Start with the scientific question and the intended final width when supplied. Keep axis
  titles and units readable at that width. Distinguish independent categories by hue, ordered
  quantities by a continuous scale, and signed matrices by a neutral zero. Keep the same group
  mapping across related panels when the user requests a supported shared palette.
- Inspect the exported figure at normal size and reduced size. Check that legends clear the
  data, category labels match source order, and markers, intervals and color keys survive
  reduction. For a busy figure, offer a wider panel or a separate companion panel before
  shrinking text. Preserve supplied observations, offsets, scientific units and uncertainty.
- When a previous plan no longer matches its template, review the new defaults with the user
  and rebuild the plan. Never patch the digest. Preserve existing editable projects.

## Request only scoped Windows permissions

- Read the complete repository, selected table, and optional local reference image.
- Write only to the active working directory (workspace) or a user-specified output folder (and,
  only when updating the skill itself, the active host's user Skill directory). Keep source data
  directories strictly read-only; never write previews, plans, or outputs into the source data folder.
- Run the local launcher, PowerShell/Python subprocesses, and an EditaPlot-owned Origin instance in
  the same active interactive Windows user session.
- In any host (Antigravity, Claude Code, Cursor, Gemini CLI, Codex, etc.), use its own scoped command approval in the interactive Windows session. If denied, stop that operation. The following Codex-specific recovery applies only when running inside Codex's isolated sandbox.
- A normal Codex command may first run under an isolated account. If the Origin worker returns
  `origin_codex_sandbox_context`, submit a formal, narrowly scoped local-execution request for that
  exact `origin-smoke` or `render` command. Rerun it only if that exact request is approved, either
  by the user when prompted or by the configured Codex auto-reviewer. Approval is not guaranteed,
  and this handoff is not a sandbox bypass. Never ask the user to copy the command into a separate
  PowerShell window or broaden the request to administrator or system-configuration access.
- Use network access only for repository download/update and locked dependency retrieval. Treat a
  user-scope winget Python installation as a separate system change that still requires explicit
  consent.
- Do not request administrator rights, mouse control, whole-drive write access, cloud upload of
  private inputs, or DCOM, registry, firewall, user-group, or Origin-installation changes. When
  Controlled Folder Access, an organization policy, cloud sync, or a read-only location blocks
  writes, request access only to the affected folder or ask for an explicit alternate output folder.

## Start with the beginner path

1. Reject unsupported platforms before installing anything. Support the secure CLI/dependency layer only
   on physical Windows 10/11 x64 with 64-bit CPython 3.11 or 3.12; recommend 3.12 for new installs.
   The locked Pillow version is 13.0.0; CPython 3.10 is no longer supported by this secure runtime.
   Target Origin/OriginPro 2021 and
   later through external `originpro`; Origin 2020b and earlier are unsupported by this route.
   Retain the complete CPython 3.10 + Origin 2024b / 10.15 record as historical evidence only.
   The current CPython 3.12.14 + Pillow 13.0.0 + Origin 2024b / 10.15.132 live regression covers
   six representative cases with smoke, complete artifacts, independent saved-project reopening,
   data/axis/physical-geometry readback, and re-exported PNG pixel identity checks. It does not
   verify every route or Origin version; Python 3.11 has no live-verification claim. Require the
   current workflow's smoke and artifact gates, and keep other 2021+ hosts capability-gated.
   State plainly that macOS (Intel/Apple Silicon), Linux, WSL,
   Wine/CrossOver, Parallels, and other VMs are unsupported in V1. `doctor` cannot reliably detect
   every VM, so ask the user to confirm a physical Windows host when that fact is unknown.
2. Locate `editaplot.cmd` in the installed Skill directory; when working from a cloned repository,
   use the repository-root `editaplot.cmd`. Use an absolute launcher path in commands. Do not make
   beginners select a Python executable or invoke `scripts/editaplot.py` directly.
3. Require the complete repository for first installation. Run repository-root
   `editaplot.cmd setup`; never instruct users to copy only `skill/editaplot`, because that omits
   the runtime. Read `references/runtime.md` for setup, discovery, and command details.
4. Reuse an existing compatible Python. For an older managed environment, rerun repository-root
   `setup` to select a compatible interpreter and rebuild only the project environment; retain the
   old environment under `.editaplot-venv.retained-*`, never change global Python, and never select
   retained backups as automatic runtime candidates. Missing compatible Python or failed dependency
   preparation must stop the upgrade, not run an older vulnerable Pillow as a fallback. If no
   compatible Python exists, explain in Chinese that installing Python
   is a system-level change. Run `winget show` first and explain the exact publisher, source, and
   agreements. Only explicit user confirmation permits a later non-interactive installation of
   `Python.Python.3.12` with user scope and x64 architecture. If winget is unavailable, provide the
   official python.org Windows installation instructions and wait for the user; never use an
   untrusted mirror or silently install Python.
5. Run `editaplot.cmd doctor` for each new workflow. Allow `doctor --repair` only for the reported
   project-local Python dependency repair. Keep all Python packages in `.editaplot-venv`. Treat
   Origin as a locally installed user-managed application; never install or modify it during repair.
6. Run `editaplot.cmd start <data-file>` for a new table. Add `--intent "<user intent>"` when the
   user states a goal. Treat its inspection and recommendation payload as internal working state.
   Use the original local source path exposed by the attachment. If the host provides only a
   temporary copied attachment and the original folder cannot be recovered, ask once for the intended
   local source/output folder before rendering; never guess an unrelated workspace destination.
7. After selecting a candidate template, run `editaplot.cmd understand <data-file>
   --template-id <id>` with the same confirmed mapping that will be used for planning. Group its
   result into a short checklist: data type; columns to draw; columns used only for support or
   validation; columns retained but not drawn; proposed figure elements; and calculations that
   will **not** be performed. Every source column must appear exactly once. If any item is
   `uncertain`, ask for a corrected mapping and run `understand` again; do not confirm or plan it.
8. Tell a beginner only: what was recognized, the best one to three chart choices, why they fit,
   and the smallest scientific decision still required. Do not dump an
   `inspect → recommend → understand → plan` pipeline or raw JSON unless they ask for technical
   detail.
9. Ask the user to confirm both a one-sentence scientific purpose and the concise element checklist.
   Freeze the exact `proposal_hash`, approved derived-item IDs, and resolved ambiguity choices in
   `--semantic-confirmation-json`. Never reuse a confirmation after the source, mapping, purpose, or
   proposal hash changes. If an older frozen plan reports `analysis_changed`, rerun `understand`,
   obtain fresh confirmation, and regenerate the plan; never hand-edit its JSON to bypass the gate.
   When confidence is low, candidate margins are small, roles or units are
   ambiguous, or a display transformation is proposed, ask only the additional focused questions
   needed.
10. If the user supplies a reference figure, first run `reference-inspect`. Codex may then describe
   only its panel/mark/encoding/layout/style grammar in the strict ReferenceFigureSpec JSON and run
   `reference-review`; the runtime performs no OCR or model inference. Show the adopted and rejected
   features, bind every essential mark to confirmed renderable user data, and obtain a separate
   hash-bound confirmation. Never copy reference values, labels, fits, phase assignments, author
   text, logos, watermarks, or the bitmap into the Origin project. Prefer verified
   `template_adaptation`; keep `controlled_composition` blocked until that exact composition has
   passed the full Origin evidence gate. A reference cannot add missing evidence or change the
   confirmed scientific element list.
   Treat style inferred from the reference as a suggestion, not as the user's instruction. Ask
   the user to choose one of three modes: keep the verified template default; use a confirmed,
   allow-listed approximation suggested by the reference; or provide exact custom values. For the
   exact mode, ask separately for colors, physical line width, fill transparency, page size, and
   legend visibility, frame, or position. An explicit user choice has precedence over a conflicting
   reference token. Freeze each reference suggestion as `applied`,
   `retained_template_default`, or `rejected`; never claim a request was applied unless the selected
   template has the same verified preview/Origin route and the required Origin object readback.
11. When color is user-selectable, run `editaplot.cmd palettes`, show
   `assets/palettes/palette-selector-public.zh-CN.png`, and recommend no more than two compatible
   `palette_id` values. Read `references/palettes.md` before freezing one.
12. Internally freeze the confirmed choice with `editaplot.cmd plan`; never hand-edit a plan or write
   a decision back to the source file. For an exact XPS request, write the confirmed values to a
   separate JSON object and pass its path with `--visual-style-json`. The supported exact fields are
   `series_colors`, `line_width_pt`, `fill_transparency_percent`, `page_size_cm`, `legend_visible`,
   `legend_position`, and `legend_frame`. Invalid explicit fields or values must fail fast and be
   corrected with the user; never silently discard them or fall back to a reference/default style.
   The render command copies this approved plan into the final output folder as `render-plan.json`.
13. Treat Origin readiness as technical state only. Doctor performs read-only discovery of
    `Origin.Application`, `Origin.ApplicationSI`, installed candidates, Python, `originpro`, and
    `OriginExt`; it never launches Origin and `ready_for_render` never means a live connection
    succeeded. If the default launch registration is present, proceed to the real pre-render smoke
    without asking the user to open Origin or confirm it again. Keep beginner output to one to three
    plain-language sentences; leave CLSIDs, registry views, candidates, and stages in JSON.
    Read the redacted `origin_execution_context` separately from `ready_for_render`. A
    `codex_sandbox` status requires the exact-command approval handoff above before COM is called;
    only an approved request may be rerun. Auto-review evaluates that individual request and does
    not pre-grant Origin access. An `unknown` Windows execution context is fail-closed and is not an
    approval request: stop before COM and report that the current Windows identity could not be
    verified.
14. Run `editaplot.cmd origin-smoke --output-dir <unique-smoke-directory>` with
    `launch_isolated`: start and own a dedicated Origin instance, perform the live smoke and version
    handshake, then apply the template capability decision. This command is mandatory after planning
    and before formal rendering. `attach_existing` is an explicit advanced mode only; never reset,
    overwrite, or close a user-owned project, and detach instead of exiting. Report failures by
    technical stage and next step without speculation.
    Never use mouse automation or provide application patches or bypass instructions. The runtime
    must attempt to clean a partial EditaPlot-owned activation and may try one fresh isolated
    instance for a retryable startup code only if cleanup succeeds. Cleanup failure returns
    `origin_activation_cleanup_failed` and stops. It must then wait with `sec -poc 30` and confirm
    `run.isOCready()` before reading the version or creating a project. Never loop, switch to
    `ApplicationSI`, edit DCOM/registry permissions, or tell a beginner to run the whole workflow as
    administrator. After the automatic attempt is exhausted, request approval for at most one retry
    in the same active Windows-user context and use a fresh empty sibling smoke directory so the
    first report remains intact. `origin_com_class_not_registered` and
    `origin_com_activation_access_denied` stop without automatic retry. Do not force-terminate a
    Python worker merely because it has run for a long time: it may own a hidden Origin instance.
    Preserve diagnostics and report the last progress stage before proposing any user-controlled
    cancellation.
    Keep the sandbox approval handoff distinct from an activation retry: the former happens before
    COM, while the latter is available only after the bounded activation/cleanup policy has run.
    When primary activation and cleanup both fail, expose only
    `primary_activation_code`, `primary_activation_stage`, `cleanup_error_code`, and
    `cleanup_error_stage`. Never include a Windows account name, local path, raw HRESULT, or raw COM
    text in that structured diagnostic payload, and never retry because both pairs are present.
    Current EditaPlot workers serialize only their active `origin-smoke` / `render` Origin section
    within one signed-in Windows session; data inspection, recommendation, and planning may remain
    concurrent. Respect `origin_job_queue` progress, which is emitted immediately when waiting and
    then about every 30 seconds. Ordering is not guaranteed to be strict FIFO. The 30-minute limit
    applies only to the waiting job: it stops that waiter without killing or interrupting the active
    holder. Do not submit a duplicate while a queue message is visible. Manual scripts, older
    EditaPlot releases, and unrelated programs are outside this coordination boundary.
15. Only after the user has confirmed the preview and plotting plan (and smoke has passed), render
    with `editaplot.cmd render <plan> --output-dir <workspace-task-output-dir>` or the matching
    single-pass standalone worker. Keep source data directories strictly read-only and write all
    deliverables into the active working directory's task folder (or the folder explicitly confirmed
    by the user in the plan). Never write into the source file's parent directory unless the user
    explicitly asks for that exact folder.
16. Run `editaplot.cmd verify <workspace-task-output-dir>` (or the matching standalone readback +
    reopen verification) against the confirmed workspace output folder and perform human visual QA
    comparing the Origin PNG side-by-side against the approved Matplotlib preview. If smoke or
    render fails, a Python/Matplotlib preview or standalone PNG/PDF/SVG is only a preview and must
    not be presented as completed Origin work (unless the user explicitly chose the Matplotlib-only
    static export branch without OPJU). Formal Origin success requires the editable OPJU, requested
    exports, object readback, and human visual QA together.

Before any render, read `references/origin-safety.md`, `references/figure-contract.md`, and
`references/verification.md`. For a new table or chart decision, read
`references/data-contracts.md`, `references/chart-selection.md`, and
`references/semantic-understanding.md`. When a reference image is supplied, also read
`references/reference-figures.md`.

## Keep scientific decisions with the user

- Treat the original data file as immutable. Never overwrite it, fill missing source columns, or
  invent measurements. Permit helper columns only in memory or the editable Origin project.
- Classify every source column before planning as primary render, secondary render, support-only,
  retain-not-render, or uncertain. Support-only and retained columns cannot become visible through
  a reference image. An unknown numeric column is a question, not another automatic curve.
- Distinguish scientific analysis from display transformation. Never silently normalize, smooth,
  fit, remove outliers, calculate error bars, identify phases, or infer material peaks.
- For GSAS/GSAS-II Rietveld data, distinguish Observed, Calculated, optional Background, supplied
  Difference, explicit Phase positions, and non-rendering control/diagnostic columns. Preserve an
  upstream Publication `Diff` exactly; never apply a second display offset.
- For XPS, keep cosmetic preferences separate from the scientific contract. A user may explicitly
  request exact series colors, physical line widths, fill transparency, a safe page/aspect ratio,
  and legend show/hide, borderless, or position choices. Apply only fields supported and read back
  by the selected verified XPS renderer; otherwise retain the default or reject the field visibly.
  Neither a user style request nor a reference image may change source values or column roles, the
  high-to-low binding-energy axis contract, component identity, residual disposition, or the
  verified single-region `set_fill_area(..., type=9)` / `-pfm 3` fill implementation.
- For FLIM, use `flim_phasor` for upstream G/S coordinates with optional groups. Keep every point,
  including points outside the reference semicircle. Confirm the mathematical semicircle helper;
  preserve equal physical G/S scales. Do not infer lifetimes, fit decays, unmix or cluster.
- For supplied event times, use `event_raster` with explicit Time/unit, Trial and Condition. Confirm
  source-order trial ordinals; blank Time entries declare inventory, not events at zero. Preserve
  every event and empty lane, and retain zero-event conditions in the borderless outside legend.
  Never detect events, calculate PSTH/rates or reorder trials by response. Read the event-table
  section of `references/data-contracts.md`; only condition-compatible palettes may replace the default.
- For SHAP, accept only externally precomputed per-sample contributions. Never train a model or
  invoke SHAP. Mean |SHAP| and optional group percentages may only summarize those supplied rows
  with the allow-listed formulas recorded in the semantic proposal and explicitly approved; never
  invent contributions or silently reorder features.
- When the user requests separate importance bars, a beeswarm and a two-level contribution ring,
  select `shap_dashboard`. Require explicit Feature Group, confirm feature/group percentages using
  one total Mean |SHAP| denominator, and offer blue–white–wine, purple–green–yellow, or red–yellow–blue.
  Freeze the selection as mapping plot_mode `dashboard_blue_red`, `dashboard_viridis`, or
  `dashboard_red_blue`; do not substitute a general categorical palette for this continuous scale.
- Confirm unknown units, error semantics, percentage denominators, meaningful order, dual axes,
  and any other choice that can change the claim.
- Recommend from the scientific question and data structure, not aesthetics alone. Refuse a
  misleading chart even when technically renderable.
- Keep template route status (`verified`, `experimental`, or `unsupported`) separate from current
  host compatibility (`verified`, `compatible_unverified`, or `blocked`). Never relabel a
  `compatible_unverified` Origin version as verified; continue only when its smoke succeeds and the
  selected template's required capabilities are available.
- Reject decorative 3D. Require a scientifically meaningful third axis; keep a new 3D route
  experimental until Z-axis, camera, OpenGL type, source mapping, four exports, editable OPJU,
  readback, and visual QA pass.
- 对于已验证的 `density_ridgeline3d`，我只接受 2–6 个真实带单位条件的 mixed-wide
  六角色表：上游提供同语义同单位的实线/虚线预计算密度，并为每组提供恰好一个 `Focal X`。
  焦点固定为 Z=0 基线 locator；不要计算 KDE、峰值、阈值、交点或焦点。当前主机还必须先通过
  实时 smoke 与 `OPEN_GL_3D` 能力检查，不能只凭模板已验证就跳过主机门禁。
- Do not send selected files to any additional network service or include them in public artifacts.
  A file explicitly provided through Codex remains subject to the user's Codex account,
  organization, and retention policies; do not claim the Skill can override those policies.
- Before inspecting medical data or reference images, require the user to confirm that the material
  follows their institution's rules, is deidentified, and has been checked for burned-in text.
- Treat `panel-plan` as a deidentification-aware layout and evidence gate, not an OCR, PHI detector,
  medical image editor, or merged editable Origin project. Preserve every verified subproject.

## Apply the publication-informed contract

For supplied time–frequency tables, choose `time_frequency` only when time, frequency and value
columns explicitly state their units and form a complete uniform grid. Preserve both coordinate
directions and every cell; use the numeric physical-axis route, not categorical `heatmap`.
The route shows sequential value magnitude with a detached scale; it performs no FFT/STFT/wavelet,
filtering, interpolation, baseline or dB conversion. A raw EEG voltage table needs upstream
processing, not an invented frequency column. Read `references/data-contracts.md` for the input
and unit contract; confirm any extra columns instead of silently drawing them.

For multichannel EEG or fluorescence traces already supplied as a table, choose `signal_stack`.
Require explicit Time/Channel/Amplitude roles and units, keep every observation and the channel
order, and confirm the additive display offsets and common unit ruler. Channel/ROI identities
remain text, including leading zeros. Do not filter, align, center, normalize, infer events or
decode acquisition files. Direct names and the ruler live outside the true time-axis data range.

- Make every chart defend one explicit conclusion or evidence role.
- Use a white background, Arial, restrained color families, clear hierarchy, and no rainbow palette,
  decorative 3D, or unjustified grid.
- Derive physical Origin dimensions from chart type, data density, series count, and label length.
  Keep fixed size only for a profile that explicitly requires it, such as legacy fixed C 1s.
- Convert documented point, line-width, and page-size units correctly. Never copy small journal-page
  font values directly into Origin API fields; read back the resulting axis and text objects.
- Keep each condition's color consistent across related panels. Freeze palette IDs and exact HEX
  values, allowed modes, safe category count, and accessibility constraints into the plan.
- Let an explicit user style request outrank a style token inferred from a reference image. Color,
  line-width, transparency, page/aspect, and legend requests are still capability-gated and must be
  classified as applied, retained default, or rejected before rendering.
- Do not let a reference image or unverified cosmetic preference silently redefine semantic color
  mappings for XPS components, signed effects, heatmaps, diagnostic lines, confusion matrices, or
  similar evidence. An explicit replacement is allowed only through that route's independently
  verified override with exact series mapping and readback.
- Give every medical panel one distinct evidence role. Freeze a shared condition-to-color map before
  composing quantitative panels; require explicit semantic confirmation for a shared legend.
- Prefer editable labels and Origin objects. A Python preview or embedded bitmap is not an Origin
  deliverable.
- Call the result “publication-informed,” never “Nature compliant” or journal-approved.

## Report the result in plain language

Return the recognized data shape and roles, selected chart and alternatives, confidence and confirmed
transformations, confirmed workspace output folder, copied plan/config, OPJU and exported image paths,
validation/readback paths, and any remaining human check. For a beginner, translate internal
identifiers into natural language, summarize environment state in one to three sentences, and put
technical paths after the concise outcome.

## Load detailed references only as needed

- `references/runtime.md`: launcher, setup, Python discovery, CLI commands, and artifacts.
- `references/chart-selection.md`: chart families, ranking rules, and support levels.
- `references/data-contracts.md`: accepted layouts, column semantics, and repair guidance.
- `references/semantic-understanding.md`: per-column use, element checklist, derived-data lineage,
  and the hash-bound confirmation gate.
- `references/reference-figures.md`: safe reference grammar, bindings, adaptation limits, and
  separate confirmation.
- `references/figure-contract.md`: evidence logic, visual hierarchy, typography, and color rules.
- `references/origin-safety.md`: local Automation and verified-API guardrails.
- `references/verification.md`: mandatory artifacts, readback, and visual QA.
- `references/showcase.md`: neutral demonstration data and gallery policy.
- `references/palettes.md`: Chinese palette selector, compatibility, and accessibility limits.
- `references/native-text-rendering.md`: Origin 2024 SR1 原生可编辑文字与独立进程导出说明。
- `references/origin-custom-recipes.md`: Origin 2024 SR1 定制绘图速查、常见避坑与单进程模板复用说明。
