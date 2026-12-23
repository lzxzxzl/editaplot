"""Single-pass embedded-Python Origin template: stacked DSC melting curves with
baseline/tangent shading, onset/peak annotations, 0 C reference line, Endo arrow,
and a bottom-left dual-Y column inset (e.g., Delta_Hm + Wf).

Pure stdlib + originpro only (no pandas/numpy) so Origin 2024's embedded Python
runs it directly in one single launch.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import sys
import traceback
from pathlib import Path
from typing import Any

RUN_DIR = Path(__file__).resolve().parent


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def require_finite_floats(path: Path, col_name: str, values: list[Any]) -> list[float]:
    """Validate an aligned numeric column with exact CSV line numbers."""
    out: list[float] = []
    errors: list[str] = []
    for row_idx, raw in enumerate(values):
        csv_line = row_idx + 2
        if isinstance(raw, (int, float)):
            fv = float(raw)
        else:
            s = str(raw).strip()
            if s == "":
                errors.append(f"文件 {path.name} 第 {csv_line} 行，列 '{col_name}' 缺失数值。")
                continue
            try:
                fv = float(s)
            except ValueError:
                errors.append(f"文件 {path.name} 第 {csv_line} 行，列 '{col_name}' 含无效数值：{raw!r}")
                continue
        if not math.isfinite(fv):
            errors.append(f"文件 {path.name} 第 {csv_line} 行，列 '{col_name}' 含非有限数值：{raw!r}")
            continue
        out.append(fv)
    if not out and not errors:
        errors.append(f"文件 {path.name} 列 '{col_name}' 为空。")
    if errors:
        preview_errs = "\n  - ".join(errors[:10])
        more = f"\n  ...（其余 {len(errors) - 10} 处同类错误已省略）" if len(errors) > 10 else ""
        raise ValueError(f"DSC 数据校验未通过（共 {len(errors)} 处异常）：\n  - {preview_errs}{more}")
    return out


def read_csv_columns(path: Path) -> tuple[list[str], dict[str, list[Any]]]:
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        headers = list(reader.fieldnames or [])
        cols: dict[str, list[Any]] = {h: [] for h in headers}
        for row in reader:
            for h in headers:
                v = row.get(h, "")
                try:
                    cols[h].append(float(v))
                except (TypeError, ValueError):
                    cols[h].append(v)
    return headers, cols


def write_cols_to_sheet(ws: Any, headers: list[str], cols: dict[str, list[Any]], axes: str | None = None) -> None:
    ws.cols = len(headers)
    for j, h in enumerate(headers):
        ax = axes[j] if axes and j < len(axes) else ("X" if j == 0 else "Y")
        ws.from_list(j, cols[h], lname=h, axis=ax)


def interp_1d(x_target: float, xs: list[float], ys: list[float]) -> float:
    if x_target <= xs[0]:
        return ys[0]
    if x_target >= xs[-1]:
        return ys[-1]
    lo, hi = 0, len(xs) - 1
    while hi - lo > 1:
        mid = (lo + hi) // 2
        if xs[mid] <= x_target:
            lo = mid
        else:
            hi = mid
    frac = (x_target - xs[lo]) / (xs[hi] - xs[lo]) if xs[hi] != xs[lo] else 0.0
    return ys[lo] + frac * (ys[hi] - ys[lo])


def pt_to_w(pt: float) -> int:
    return int(round(pt * 500.0))


def set_layer_box_pct(layer: Any, left: float, top: float, width: float, height: float) -> None:
    layer.activate()
    layer.set_int("unit", 1)
    layer.set_float("left", float(left))
    layer.set_float("top", float(top))
    layer.set_float("width", float(width))
    layer.set_float("height", float(height))
    layer.set_int("fixed", 0)
    layer.set_float("factor", 1.0)
    layer.obj.LT_execute(
        f"layer.unit=1; layer.left={left:g}; layer.top={top:g}; "
        f"layer.width={width:g}; layer.height={height:g}; doc -uw;"
    )


def remove_labels(layer: Any, names: tuple[str, ...]) -> None:
    for nm in names:
        try:
            ob = layer.label(nm)
            if ob is not None:
                ob.remove()
        except Exception:
            pass


def add_scale_text(
    op: Any,
    layer: Any,
    name: str,
    text: str,
    x: float,
    y: float,
    *,
    size_pt: float,
    color: str,
    bold: bool = False,
    halign: int = 0,
    rotate: float = 0.0,
) -> Any:
    rich_text = f"\\b({text})" if bold and not text.startswith("\\b(") else text
    layer.activate()
    layer.obj.LT_execute(f'label -n {name} "tmp";')
    lbl = layer.label(name)
    if lbl is None:
        raise RuntimeError(f"Failed to add native label {name!r}")
    lbl.text = rich_text
    lbl.set_int("attach", 2)
    lbl.set_float("fsize", float(size_pt))
    lbl.set_int("bold", 1 if bold else 0)
    lbl.color = op.ocolor(color)
    lbl.set_int("frame", 0)
    lbl.set_float("rotate", float(rotate))
    al = {0: 0, 1: 1, 2: 2}.get(halign, 0)
    layer.obj.LT_execute(
        f"{name}.font=font(Arial);"
        f"{name}.fsize={size_pt};"
        f"{name}.bold={1 if bold else 0};"
        f"{name}.attach=2;"
        f"{name}.halign={al};"
        f"{name}.rotate={rotate};"
        "doc -uw;"
    )
    if halign == 0:
        layer.obj.LT_execute(f"{name}.x={x}+{name}.dx/2; {name}.y={y};")
    elif halign == 2:
        layer.obj.LT_execute(f"{name}.x={x}-{name}.dx/2; {name}.y={y};")
    else:
        layer.obj.LT_execute(f"{name}.x={x}; {name}.y={y};")
    return lbl


def run() -> None:
    op = None
    owns_process = False
    stage = "load_config"
    try:
        ptr = RUN_DIR / ".worker-config-name"
        cfg_name = ptr.read_text(encoding="utf-8").strip() if ptr.exists() else "worker-config.json"
        cfg_path = (RUN_DIR / cfg_name).resolve(strict=True)
        cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))

        stage = "verify_launch_receipt"
        sys.path.insert(0, str(RUN_DIR))
        from standalone_origin_export import snapshot, verify_launch_receipt

        verify_launch_receipt(cfg_path)
        import originpro as op

        if getattr(op, "oext", False):
            raise RuntimeError("Worker must run inside embedded Python of standalone Origin.")
        owns_process = True

        stage = "load_inputs"
        sum_path = Path(cfg["summary_csv"]).resolve(strict=True)
        cur_path = Path(cfg["curves_csv"]).resolve(strict=True)
        sum_sha_before = sha256_file(sum_path)
        cur_sha_before = sha256_file(cur_path)

        sum_headers, sum_cols = read_csv_columns(sum_path)
        cur_headers, cur_cols = read_csv_columns(cur_path)
        temp_col = cfg.get("temp_col", "Temperature_C")
        if temp_col not in cur_cols:
            raise ValueError(f"文件 {cur_path.name} 缺少温度列 '{temp_col}'。")
        temp = require_finite_floats(cur_path, temp_col, cur_cols[temp_col])

        sample_rows: dict[str, dict[str, Any]] = {}
        n_sum = len(sum_cols["Sample"])
        for i in range(n_sum):
            s_name = str(sum_cols["Sample"][i])
            sample_rows[s_name] = {h: sum_cols[h][i] for h in sum_headers}

        samples_top = list(cfg.get("samples_top_to_bottom") or reversed(list(sample_rows.keys())))
        bar_order = list(cfg.get("inset_bar_order") or list(sample_rows.keys()))
        colors: dict[str, str] = dict(cfg["colors"])
        dark_text = cfg.get("dark_text", "#1F2328")
        gray_zero = cfg.get("gray_zero", "#8E96A4")
        gray_zero_txt = cfg.get("gray_zero_text", "#6F7785")

        page_w_cm, page_h_cm = cfg.get("page_cm", [20.0, 15.25])
        x_from, x_to, x_inc = cfg.get("x_limits", [min(temp), max(temp), 10.0])
        y_from, y_to, y_inc = cfg.get("y_limits", [-2.35, 3.10, 1.0])
        hm_ylim = float(cfg.get("inset_hm_ylim", 175.0))
        wf_ratio = float(cfg.get("inset_wf_ratio", 3.335))
        shade_trans = float(cfg.get("shading_transparency", 82.0))
        tangent_ext = cfg["tangent_ext"]
        onset_label_pos = cfg["onset_label_pos"]
        sample_label_pos = cfg["sample_label_pos"]

        out_dir = Path(cfg.get("output_dir") or RUN_DIR).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        result_name = cfg.get("result_name", "dsc_melting.opju")
        graph_name = cfg.get("graph_name", "DSCMelting")
        export_formats = [f.lower().lstrip(".") for f in cfg.get("export_formats", ["png"])]
        width_px = int(cfg.get("width_px", 2400))

        stage = "build_workbooks"
        op.new(asksave=False)

        wb_sum = op.new_book("w", lname="DSCSummary")
        wb_sum.name = "DSCSummary"
        ws_sum = wb_sum[0]
        ws_sum.name = "Summary"
        write_cols_to_sheet(ws_sum, sum_headers, sum_cols, "X" + "Y" * (len(sum_headers) - 1))

        wb_cur = op.new_book("w", lname="DSCCurves")
        wb_cur.name = "DSCCurves"
        ws_cur = wb_cur[0]
        ws_cur.name = "Curves"
        write_cols_to_sheet(ws_cur, cur_headers, cur_cols, "X" + "Y" * (len(cur_headers) - 1))
        cur_idx = {h: j for j, h in enumerate(cur_headers)}

        wb_hlp = op.new_book("w", lname="DSCHelpers")
        wb_hlp.name = "DSCHelpers"

        shade_sheets: dict[str, Any] = {}
        guides_headers: list[str] = ["ZeroX", "ZeroY"]
        guides_cols: dict[str, list[float]] = {"ZeroX": [0.0, 0.0], "ZeroY": [y_from, y_to]}

        for idx, sample in enumerate(samples_top):
            row = sample_rows[sample]
            off = float(row["Stack_Offset_Wg"])
            y_col_name = f"{sample}_stacked_Wg"
            if y_col_name not in cur_cols:
                raise ValueError(f"文件 {cur_path.name} 缺少曲线列 '{y_col_name}'。")
            y_stack = require_finite_floats(cur_path, y_col_name, cur_cols[y_col_name])
            if len(y_stack) != len(temp):
                raise ValueError(
                    f"文件 {cur_path.name} 中列 '{temp_col}' 与 '{y_col_name}' 长度不一致（{len(temp)} vs {len(y_stack)}）。"
                )

            t_b0, t_b1 = float(row["T_base_start_C"]), float(row["T_base_end_C"])
            y_b0, y_b1 = float(row["Y_base_start_Wg"]) + off, float(row["Y_base_end_Wg"]) + off
            t_on, y_on = float(row["T_onset_C"]), float(row["Y_onset_Wg"]) + off
            t_st = float(row["T_steep_C"])
            t_pk, y_pk = float(row["T_peak_C"]), float(row["Y_peak_Wg"]) + off

            t_seg, y_low_seg, y_base_seg = [], [], []
            span_b = (t_b1 - t_b0) or 1.0
            for tv, yv in zip(temp, y_stack):
                if t_b0 <= tv <= t_b1:
                    yb = y_b0 + (y_b1 - y_b0) * ((tv - t_b0) / span_b)
                    t_seg.append(tv)
                    y_base_seg.append(yb)
                    y_low_seg.append(min(yv, yb))

            ws_sh = wb_hlp[0] if idx == 0 else wb_hlp.add_sheet(name=f"Shade{sample}")
            ws_sh.name = f"Shade{sample}"
            sh_headers = ["Temp_C", f"Curve_{sample}", f"Base_{sample}"]
            write_cols_to_sheet(
                ws_sh,
                sh_headers,
                {"Temp_C": t_seg, f"Curve_{sample}": y_low_seg, f"Base_{sample}": y_base_seg},
                "XYY",
            )
            shade_sheets[sample] = ws_sh

            y_st = interp_1d(t_st, temp, y_stack)
            slope = (y_st - y_on) / (t_st - t_on)
            t_lo, t_hi = tangent_ext[sample]
            y_lo = y_on + slope * (t_lo - t_on)
            y_hi = y_on + slope * (t_hi - t_on)

            lx, ly = onset_label_pos[sample]
            dx = t_on - (lx + 0.5)
            dy = y_on - ly
            pairs = [
                (f"BaseX_{sample}", [t_b0, t_b1], f"BaseY_{sample}", [y_b0, y_b1]),
                (f"TanX_{sample}", [t_lo, t_hi], f"TanY_{sample}", [y_lo, y_hi]),
                (f"LeadX_{sample}", [lx + 0.55, t_on - 0.08 * dx], f"LeadY_{sample}", [ly - 0.04, y_on - 0.08 * dy]),
                (f"PkX_{sample}", [t_pk, t_pk], f"PkY_{sample}", [y_pk - 0.13, y_pk + 0.08]),
                (f"OnX_{sample}", [t_on], f"OnY_{sample}", [y_on]),
            ]
            for kx, vx, ky, vy in pairs:
                guides_headers.extend([kx, ky])
                guides_cols[kx] = vx
                guides_cols[ky] = vy

        ws_guides = wb_hlp.add_sheet(name="Guides")
        max_len = max(len(v) for v in guides_cols.values())
        guides_padded = {k: v + [math.nan] * (max_len - len(v)) for k, v in guides_cols.items()}
        write_cols_to_sheet(ws_guides, guides_headers, guides_padded, "XY" * (len(guides_headers) // 2))
        g_idx = {h: j for j, h in enumerate(guides_headers)}

        hm_vals = [float(sample_rows[s]["Delta_Hm_J_g"]) for s in bar_order]
        wf_vals = [float(sample_rows[s]["Wf_pct"]) for s in bar_order]
        inset_headers = ["XPos", "Sample", "Delta_Hm_J_g", "Wf_pct"] + [f"Hm_{s}" for s in bar_order]
        inset_cols: dict[str, list[Any]] = {
            "XPos": [float(i + 1) for i in range(len(bar_order))],
            "Sample": bar_order,
            "Delta_Hm_J_g": hm_vals,
            "Wf_pct": wf_vals,
        }
        for i, s in enumerate(bar_order):
            col_vals = [math.nan] * len(bar_order)
            col_vals[i] = hm_vals[i]
            inset_cols[f"Hm_{s}"] = col_vals
        ws_inset = wb_hlp.add_sheet(name="InsetBars")
        write_cols_to_sheet(ws_inset, inset_headers, inset_cols, "XLYY" + "Y" * len(bar_order))

        stage = "build_graph"
        graph = op.new_graph(lname=graph_name, template="line")
        graph.name = graph_name
        graph.activate()
        op.lt_exec(
            "page.updatetoprinter=0;page.kar=0;page.autosize=0;"
            f"page.width=({page_w_cm / 2.54:g})*page.resx;"
            f"page.height=({page_h_cm / 2.54:g})*page.resy;"
            "page.color=color(white);doc -uw;"
        )
        font_code = int(round(float(op.lt_float("font(Arial)"))))

        layer1 = graph[0]
        remove_labels(layer1, ("Legend", "legend", "YR", "XT", "yr", "xt"))
        l1_left, l1_top, l1_width, l1_height = cfg.get("layer1_box_pct", [9.2, 2.2, 88.6, 85.4])
        set_layer_box_pct(layer1, l1_left, l1_top, l1_width, l1_height)
        layer1.obj.LT_execute("layer.color=color(white);")

        p_zero = layer1.add_plot(ws_guides, coly=g_idx["ZeroY"], colx=g_idx["ZeroX"], type="l")
        p_zero.color = gray_zero
        p_zero.set_cmd(f"-c color({gray_zero})", f"-w {pt_to_w(1.25)}", "-d 2")

        for sample in samples_top:
            col_hex = colors[sample]
            col_code = int(op.ocolor(col_hex))
            ws_sh = shade_sheets[sample]
            p_low = layer1.add_plot(ws_sh, coly=1, colx=0, type="l")
            p_low_idx = len(layer1.plot_list())
            p_base = layer1.add_plot(ws_sh, coly=2, colx=0, type="l")
            p_low.set_cmd("-w 0")
            p_base.set_cmd("-w 0")
            p_low.set_fill_area(above=col_code, type=9, below=col_code)
            layer1.obj.LT_execute(f"range __fl={p_low.lt_range()}; set __fl -pfm 0; set __fl -pfp 0; set __fl -p2fp 0;")
            layer1.set_float(f"plot{p_low_idx}.transparency", shade_trans)

        for sample in samples_top:
            col_hex = colors[sample]
            p_bl = layer1.add_plot(ws_guides, coly=g_idx[f"BaseY_{sample}"], colx=g_idx[f"BaseX_{sample}"], type="l")
            p_bl.color = col_hex
            p_bl.set_cmd(f"-c color({col_hex})", f"-w {pt_to_w(1.15)}", "-d 1", "-t 25")
            p_tn = layer1.add_plot(ws_guides, coly=g_idx[f"TanY_{sample}"], colx=g_idx[f"TanX_{sample}"], type="l")
            p_tn.color = col_hex
            p_tn.set_cmd(f"-c color({col_hex})", f"-w {pt_to_w(1.15)}", "-d 1", "-t 18")

        for sample in samples_top:
            col_hex = colors[sample]
            p_main = layer1.add_plot(ws_cur, coly=cur_idx[f"{sample}_stacked_Wg"], colx=cur_idx[temp_col], type="l")
            p_main.color = col_hex
            p_main.set_cmd(f"-c color({col_hex})", f"-w {pt_to_w(2.2)}", "-d 0")

        for sample in samples_top:
            col_hex = colors[sample]
            p_ld = layer1.add_plot(ws_guides, coly=g_idx[f"LeadY_{sample}"], colx=g_idx[f"LeadX_{sample}"], type="l")
            p_ld.color = col_hex
            p_ld.set_cmd(f"-c color({col_hex})", f"-w {pt_to_w(0.95)}", "-d 0", "-t 12")
            p_pk = layer1.add_plot(ws_guides, coly=g_idx[f"PkY_{sample}"], colx=g_idx[f"PkX_{sample}"], type="l")
            p_pk.color = col_hex
            p_pk.set_cmd(f"-c color({col_hex})", f"-w {pt_to_w(1.10)}", "-d 1")
            p_halo = layer1.add_plot(ws_guides, coly=g_idx[f"OnY_{sample}"], colx=g_idx[f"OnX_{sample}"], type="y")
            p_halo.color = "#FFFFFF"
            p_halo.symbol_kind = 2
            p_halo.symbol_interior = 0
            p_halo.symbol_size = 8.2
            p_dot = layer1.add_plot(ws_guides, coly=g_idx[f"OnY_{sample}"], colx=g_idx[f"OnX_{sample}"], type="y")
            p_dot.color = col_hex
            p_dot.symbol_kind = 2
            p_dot.symbol_interior = 0
            p_dot.symbol_size = 5.6

        layer1.activate()
        layer1.set_xlim(x_from, x_to, x_inc)
        layer1.set_ylim(y_from, y_to, y_inc)
        for k, v in (
            ("x.showGrids", 0), ("y.showGrids", 0), ("x.showAxes", 3), ("y.showAxes", 3),
            ("x.atZero", 0), ("y.atZero", 0), ("x.ticks", 5), ("x2.ticks", 5),
            ("y.ticks", 0), ("y2.ticks", 0), ("x.minorTicks", 0), ("x2.minorTicks", 0),
            ("y.minorTicks", 0), ("y2.minorTicks", 0), ("x.showLabels", 1), ("x.showlabel", 1),
            ("x.label.show", 1), ("x.label.font", font_code), ("x.label.color", int(op.ocolor(dark_text))),
            ("x2.showlabel", 0), ("x2.label.show", 0), ("y.showLabels", 0), ("y.showlabel", 0),
            ("y.label.show", 0), ("y2.showlabel", 0), ("y2.label.show", 0),
        ):
            layer1.set_int(k, v)
        layer1.set_float("x.label.pt", 12.0)
        for ax_nm in ("x", "x2", "y", "y2"):
            layer1.set_float(f"{ax_nm}.thickness", 1.4)
            layer1.set_float(f"{ax_nm}.tickthickness", 1.4)
            layer1.set_float(f"{ax_nm}.ticklength", 5.5)
            layer1.set_int(f"{ax_nm}.color", int(op.ocolor(dark_text)))

        layer1.axis("x").title = "Temperature (°C)"
        layer1.axis("y").title = "Heat Flow (W g-1)"
        xb_lbl = layer1.label("xb")
        if xb_lbl is not None:
            xb_lbl.text = r"\b(Temperature (°C))"
            xb_lbl.set_int("font", font_code)
            xb_lbl.set_float("fsize", 13.5)
            xb_lbl.set_int("bold", 1)
            xb_lbl.color = op.ocolor(dark_text)
        yl_lbl = layer1.label("yl")
        if yl_lbl is not None:
            yl_lbl.text = "\\b(Heat Flow (W g\\+(\u22121)))"
            yl_lbl.set_int("font", font_code)
            yl_lbl.set_float("fsize", 13.5)
            yl_lbl.set_int("bold", 1)
            yl_lbl.color = op.ocolor(dark_text)
        layer1.obj.LT_execute("doc -uw;")

        add_scale_text(op, layer1, "ZeroLabel", "0 °C", 0.55, y_to - 0.16, size_pt=11.5, color=gray_zero_txt, halign=0)
        for sample in samples_top:
            row = sample_rows[sample]
            col_hex = colors[sample]
            off = float(row["Stack_Offset_Wg"])
            t_on = float(row["T_onset_C"])
            t_pk = float(row["T_peak_C"])
            y_pk = float(row["Y_peak_Wg"]) + off
            sx, sy = sample_label_pos[sample]
            add_scale_text(op, layer1, f"Lbl{sample}", sample, sx, sy, size_pt=12.5, color=col_hex, bold=True, halign=0)
            lx, ly = onset_label_pos[sample]
            sign_str = f"+{t_on:.2f}" if t_on > 0 else f"\u2212{abs(t_on):.2f}"
            add_scale_text(op, layer1, f"Onset{sample}", f"\\i(T)\\-(onset) = {sign_str} °C", lx, ly, size_pt=11.0, color=col_hex, halign=2)
            add_scale_text(op, layer1, f"Peak{sample}", f"{t_pk:.2f} °C", t_pk + 1.15, y_pk - 0.05, size_pt=10.8, color=col_hex, halign=0)

        endo_x = float(cfg.get("endo_x", -40.8))
        endo_yl = float(cfg.get("endo_y_label", 0.98))
        endo_y1, endo_y2 = cfg.get("endo_arrow_y", [0.82, 0.36])
        add_scale_text(op, layer1, "EndoLabel", "Endo", endo_x, endo_yl, size_pt=11.5, color=dark_text, bold=True, halign=1)
        layer1.obj.LT_execute(
            f"draw -n EndoArrow -l {{{endo_x:g}, {endo_y1:g}, {endo_x:g}, {endo_y2:g}}};"
            "EndoArrow.attach=2; EndoArrow.linewidth=1.6; EndoArrow.color=color(#1F2328);"
            "EndoArrow.arrowendshape=2; EndoArrow.arrowendwidth=5; EndoArrow.arrowendlength=7; doc -uw;"
        )

        # Layer 2: Bottom-left inset bars (left Y = Delta_Hm)
        rel_l, rel_b, rel_w, rel_h = cfg.get("inset_rel_box", [0.110, 0.079, 0.431, 0.276])
        in_left = l1_left + rel_l * l1_width
        in_width = rel_w * l1_width
        in_height = rel_h * l1_height
        in_top = (l1_top + l1_height) - (rel_b + rel_h) * l1_height

        layer2 = graph.add_layer(0)
        layer2.activate()
        set_layer_box_pct(layer2, in_left, in_top, in_width, in_height)
        layer2.obj.LT_execute("layer.color=color(white);")

        for p_i, s_name in enumerate(bar_order, start=1):
            col_let = chr(ord("E") + p_i - 1)
            inset_range = f"{ws_inset.lt_range(False)}!(A,{col_let})"
            if not op.lt_exec(f"plotxy iy:={inset_range} plot:=203 ogl:=[{graph.name}]2!;"):
                raise RuntimeError(f"Origin plotxy failed for inset bar {s_name}.")
            layer2.activate()
            p_bar = layer2.plot_list()[-1]
            col_hex = colors[s_name]
            c_code = int(op.ocolor(col_hex))
            p_bar.color = col_hex
            p_bar.set_cmd("-w 0", "-vg 48")
            layer2.obj.LT_execute(
                f"range __b{p_i}={p_bar.lt_range()};"
                f"set __b{p_i} -pfb {c_code}; set __b{p_i} -pfp 0; set __b{p_i} -c {c_code}; doc -uw;"
            )
            layer2.set_float(f"plot{p_i}.transparency", 0.0)

        n_bars = len(bar_order)
        layer2.set_xlim(0.45, n_bars + 0.55, 1.0)
        layer2.set_ylim(0.0, hm_ylim, 50.0)
        for k, v in (
            ("x.showGrids", 0), ("y.showGrids", 0), ("x.showAxes", 3), ("y.showAxes", 1),
            ("x.ticks", 0), ("x2.ticks", 0), ("y.ticks", 5), ("y2.ticks", 0),
            ("x.minorTicks", 0), ("y.minorTicks", 0), ("x.showLabels", 0), ("x.showlabel", 0),
            ("x.label.show", 0), ("x2.showlabel", 0), ("x2.label.show", 0),
            ("y.showLabels", 1), ("y.showlabel", 1), ("y.label.show", 1),
            ("y.label.font", font_code), ("y.label.color", int(op.ocolor(dark_text))),
            ("y2.showlabel", 0), ("y2.label.show", 0),
        ):
            layer2.set_int(k, v)
        layer2.set_float("y.label.pt", 9.8)
        for ax_nm in ("x", "x2", "y"):
            layer2.set_float(f"{ax_nm}.thickness", 1.15)
            layer2.set_float(f"{ax_nm}.tickthickness", 1.15)
            layer2.set_float(f"{ax_nm}.ticklength", 4.2)
            layer2.set_int(f"{ax_nm}.color", int(op.ocolor(dark_text)))
        remove_labels(layer2, ("Legend", "legend", "xb", "yl", "YR", "XT", "yr", "xt"))

        for x_i, (s_name, hm_v, wf_v) in enumerate(zip(bar_order, hm_vals, wf_vals), start=1):
            add_scale_text(op, layer2, f"InCat{s_name}", s_name, float(x_i), -16.0, size_pt=10.0, color=dark_text, bold=True, halign=1)
            add_scale_text(op, layer2, f"InHm{s_name}", f"{hm_v:.1f}", float(x_i), hm_v + 10.5, size_pt=9.8, color=dark_text, bold=True, halign=1)
            add_scale_text(op, layer2, f"InWf{s_name}", f"{wf_v:.1f}%", float(x_i), hm_v * 0.46, size_pt=9.5, color="#FFFFFF", bold=True, halign=1)
        add_scale_text(op, layer2, "InYTitle", "\u0394\\i(H)\\-(m) (J g\\+(\u22121))", -0.12, hm_ylim * 0.50, size_pt=10.2, color=dark_text, halign=1, rotate=90.0)

        # Layer 3: Linked Right-Y axis overlay for Wf (%)
        layer3 = graph.add_layer(0)
        layer3.activate()
        set_layer_box_pct(layer3, in_left, in_top, in_width, in_height)
        wf_ylim = hm_ylim / wf_ratio
        layer3.set_xlim(0.45, n_bars + 0.55, 1.0)
        layer3.set_ylim(0.0, wf_ylim, 20.0)
        for k, v in (
            ("x.showGrids", 0), ("y.showGrids", 0), ("x.showAxes", 0), ("y.showAxes", 2),
            ("x.ticks", 0), ("x2.ticks", 0), ("y.ticks", 0), ("y2.ticks", 5),
            ("x.minorTicks", 0), ("y.minorTicks", 0), ("x.showLabels", 0), ("x.showlabel", 0),
            ("x.label.show", 0), ("x2.showlabel", 0), ("x2.label.show", 0),
            ("y.showLabels", 2), ("y.showlabel", 0), ("y.label.show", 0),
            ("y2.showlabel", 1), ("y2.label.show", 1), ("y2.label.font", font_code),
            ("y2.label.color", int(op.ocolor(dark_text))),
        ):
            layer3.set_int(k, v)
        layer3.set_float("y2.label.pt", 9.8)
        layer3.set_float("y2.thickness", 1.15)
        layer3.set_float("y2.tickthickness", 1.15)
        layer3.set_float("y2.ticklength", 4.2)
        layer3.set_int("y2.color", int(op.ocolor(dark_text)))
        layer3.obj.LT_execute("layer.color=0;")
        remove_labels(layer3, ("Legend", "legend", "xb", "yl", "yr", "YR", "XT", "xt"))
        add_scale_text(op, layer3, "InY2Title", "\\i(W)\\-(f) (%)", n_bars + 1.06, wf_ylim * 0.50, size_pt=10.2, color=dark_text, halign=1, rotate=90.0)

        layer1.activate()
        op.lt_exec("doc -uw;")

        # Native-text edit/readback/restore test
        stage = "native_text_edit_test"
        test_lbl = layer1.label(f"Lbl{samples_top[0]}")
        orig_txt = test_lbl.text
        test_lbl.text = "Native text edit verified"
        if test_lbl.text != "Native text edit verified":
            raise RuntimeError("Native text edit/readback test failed.")
        test_lbl.text = orig_txt

        # Save, reopen, and verify exact worksheet & graph state
        stage = "save_and_reopen"
        target_opju = out_dir / result_name
        before = snapshot(op)
        if not op.save(str(target_opju)):
            raise RuntimeError(f"Origin failed to save {target_opju}")
        op.new(asksave=False)
        if not op.open(str(target_opju)):
            raise RuntimeError(f"Origin failed to reopen {target_opju}")
        after = snapshot(op)
        if json.dumps(before, sort_keys=True, allow_nan=True, default=str) != json.dumps(after, sort_keys=True, allow_nan=True, default=str):
            raise RuntimeError("Worksheet or graph state changed after save/reopen.")

        # Export ONLY requested formats
        stage = "export"
        graph = op.find_graph(graph_name)
        graph.activate()
        artifacts = []
        stem = Path(result_name).stem
        for ext in export_formats:
            out_img = out_dir / f"{stem}.{ext}"
            if not graph.save_fig(str(out_img), width=width_px) or out_img.stat().st_size <= 0:
                raise RuntimeError(f"Origin export failed for {out_img}")
            artifacts.append({"path": str(out_img), "bytes": out_img.stat().st_size})

        if sha256_file(sum_path) != sum_sha_before or sha256_file(cur_path) != cur_sha_before:
            raise RuntimeError("Source CSV hash changed unexpectedly.")

        report = {
            "status": "passed",
            "route": "standalone_origin_single_pass_embedded_python",
            "template": "dsc_stacked_inset_worker.py",
            "origin_version": op.lt_float("@V"),
            "result_project": str(target_opju),
            "result_project_bytes": target_opju.stat().st_size,
            "source_unchanged": True,
            "project_reopened": True,
            "worksheet_and_graph_state_exact": True,
            "native_text_edit_test_passed": True,
            "artifacts": artifacts,
            "visual_qa": "pending",
        }
        (RUN_DIR / "standalone-verify.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    except Exception:
        (RUN_DIR / "standalone-error.json").write_text(
            json.dumps({"status": "failed", "stage": stage, "error": traceback.format_exc()}, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )
        raise
    finally:
        if owns_process and op is not None:
            op.lt_exec("doc -s;exit;")


if __name__ == "__main__":
    run()
