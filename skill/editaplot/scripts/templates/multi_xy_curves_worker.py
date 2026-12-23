"""Single-pass embedded-Python Origin template: multi-series XY curve plots
(e.g., uniaxial tensile / compressive stress-strain curves from Origin-style 3-header CSVs)
with exact reference palette, 2-column borderless native legend, inward bottom/left ticks,
native-text edit/readback verification, save/reopen verification, and on-demand PNG export.

Pure Python stdlib + originpro only (no pandas/numpy) for Origin 2024 embedded Python.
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


def load_origin_3header_csv(path: Path) -> list[dict[str, Any]]:
    """Strictly parse an Origin 3-header (Long Name, Units, Comments) paired-XY CSV.

    Normal trailing blank pairs (both X and Y empty because curves have different
    lengths) are skipped cleanly. Any half-empty pair, non-numeric value, or
    non-finite value (NaN/Inf) raises ValueError with exact file, series, CSV
    line number, and raw cell values — guaranteeing X and Y can never desync.
    """
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        rows = list(csv.reader(f))
    if len(rows) < 4:
        raise ValueError(
            f"文件 {path.name} 行数不足（需要至少 3 行表头 + 1 行数据，实际仅 {len(rows)} 行）。"
        )
    long_names, units, comments = rows[0], rows[1], rows[2]
    data_rows = rows[3:]
    n_pairs = len(long_names) // 2
    if n_pairs <= 0:
        raise ValueError(f"文件 {path.name} 表头列数不足，无法识别 X/Y 成对数据列。")

    series: list[dict[str, Any]] = []
    errors: list[str] = []
    for k in range(n_pairs):
        def _cell(row: list[str], idx: int) -> str:
            return row[idx].strip() if idx < len(row) else ""

        name = _cell(comments, 2 * k) or _cell(comments, 2 * k + 1) or f"Series_{k + 1}"
        xs: list[float] = []
        ys: list[float] = []
        for row_idx, r in enumerate(data_rows):
            csv_line = row_idx + 4  # 1-based line number in CSV (after 3 header rows)
            sx = _cell(r, 2 * k)
            sy = _cell(r, 2 * k + 1)
            if sx == "" and sy == "":
                continue
            if sx == "" or sy == "":
                errors.append(
                    f"文件 {path.name} 第 {csv_line} 行，曲线 '{name}' 缺失半边数据：X={sx!r}, Y={sy!r}"
                )
                continue
            try:
                xv = float(sx)
            except ValueError:
                errors.append(
                    f"文件 {path.name} 第 {csv_line} 行，曲线 '{name}' 的 X 值无效：{sx!r}（同行为 Y={sy!r}）"
                )
                continue
            try:
                yv = float(sy)
            except ValueError:
                errors.append(
                    f"文件 {path.name} 第 {csv_line} 行，曲线 '{name}' 的 Y 值无效：{sy!r}（同行为 X={sx!r}）"
                )
                continue
            if not (math.isfinite(xv) and math.isfinite(yv)):
                errors.append(
                    f"文件 {path.name} 第 {csv_line} 行，曲线 '{name}' 含非有限数值（NaN/Inf）：X={sx!r}, Y={sy!r}"
                )
                continue
            xs.append(xv)
            ys.append(yv)

        if not xs:
            errors.append(f"文件 {path.name} 中曲线 '{name}' 没有读取到任何有效 X/Y 数据点。")
        elif len(xs) != len(ys):
            errors.append(f"文件 {path.name} 中曲线 '{name}' X/Y 长度不一致（X={len(xs)}, Y={len(ys)}）。")

        series.append(
            {
                "name": name,
                "x_lname": _cell(long_names, 2 * k),
                "y_lname": _cell(long_names, 2 * k + 1),
                "x_unit": _cell(units, 2 * k),
                "y_unit": _cell(units, 2 * k + 1),
                "x": xs,
                "y": ys,
            }
        )

    if errors:
        preview_errs = "\n  - ".join(errors[:10])
        more = f"\n  ...（其余 {len(errors) - 10} 处同类错误已省略）" if len(errors) > 10 else ""
        raise ValueError(
            f"数据校验未通过（共发现 {len(errors)} 处异常，已阻止绘图以防数据错位）：\n  - {preview_errs}{more}"
        )
    return series


def pt_to_w(pt: float) -> int:
    return int(round(pt * 500.0))


def remove_labels(layer: Any, names: tuple[str, ...]) -> None:
    for nm in names:
        try:
            ob = layer.label(nm)
            if ob is not None:
                ob.remove()
        except Exception:
            pass


def build_one_figure(op: Any, job: dict[str, Any], out_dir: Path, export_formats: list[str], width_px: int) -> dict[str, Any]:
    csv_path = Path(job["csv_path"]).resolve(strict=True)
    src_hash_before = sha256_file(csv_path)
    series = load_origin_3header_csv(csv_path)

    palette: list[str] = list(job["palette"])
    label_map: dict[str, str] = dict(job.get("label_map") or {})
    page_w_cm, page_h_cm = job.get("page_cm", [14.5, 12.6])
    l_left, l_top, l_width, l_height = job.get("layer_box_pct", [15.5, 4.0, 81.0, 80.5])
    x0, x1, xs = job["x_limits"]
    y0, y1, ys = job["y_limits"]
    line_pt = float(job.get("line_pt", 2.0))
    graph_name = job["graph_name"]
    result_name = job["result_name"]

    op.new(asksave=False)
    wb = op.new_book("w", lname=job.get("book_name", "Data"))
    wb.name = job.get("book_name", "Data")
    ws = wb[0]
    ws.name = "Curves"
    ws.cols = len(series) * 2

    for k, s in enumerate(series):
        ws.from_list(2 * k, s["x"], lname=s["x_lname"], units=s["x_unit"], comments=s["name"], axis="X")
        ws.from_list(2 * k + 1, s["y"], lname=s["y_lname"], units=s["y_unit"], comments=s["name"], axis="Y")

    g = op.new_graph(lname=graph_name, template="line")
    g.name = graph_name
    g.activate()
    op.lt_exec(
        "page.updatetoprinter=0;page.kar=0;page.autosize=0;"
        f"page.width=({page_w_cm / 2.54:g})*page.resx;"
        f"page.height=({page_h_cm / 2.54:g})*page.resy;"
        "page.color=color(white);doc -uw;"
    )
    font_code = int(round(float(op.lt_float("font(Arial)"))))

    gl = g[0]
    gl.activate()
    remove_labels(gl, ("Legend", "legend", "XT", "YR", "xt", "yr"))
    gl.set_int("unit", 1)
    gl.set_float("left", float(l_left))
    gl.set_float("top", float(l_top))
    gl.set_float("width", float(l_width))
    gl.set_float("height", float(l_height))
    gl.set_int("fixed", 0)
    gl.set_float("factor", 1.0)
    gl.obj.LT_execute(
        f"layer.unit=1; layer.left={l_left:g}; layer.top={l_top:g}; "
        f"layer.width={l_width:g}; layer.height={l_height:g}; layer.color=color(white); doc -uw;"
    )

    for k, s in enumerate(series):
        col_hex = palette[k % len(palette)]
        p = gl.add_plot(ws, colx=2 * k, coly=2 * k + 1, type="l")
        p.color = col_hex
        p.set_cmd(f"-c color({col_hex})", f"-w {pt_to_w(line_pt)}", "-d 0")

    gl.activate()
    gl.set_xlim(x0, x1, xs)
    gl.set_ylim(y0, y1, ys)
    for ax in ("x", "y"):
        for k_prop, val in (
            ("showGrids", 0), ("showAxes", 3), ("atZero", 0),
            ("ticks", 5), ("minorTicks", 0),
            ("showLabels", 1), ("showlabel", 1), ("label.show", 1),
            ("label.font", font_code), ("label.color", 1), ("label.bold", 0), ("color", 1),
        ):
            gl.set_int(f"{ax}.{k_prop}", val)
        gl.set_float(f"{ax}.label.pt", float(job.get("tick_pt", 11.5)))
        gl.set_float(f"{ax}.label.rotate", 0.0)
        gl.set_float(f"{ax}.thickness", 1.35)
        gl.set_float(f"{ax}.tickthickness", 1.35)
        gl.set_float(f"{ax}.ticklength", 5.0)
    for ax in ("x2", "y2"):
        gl.set_int(f"{ax}.ticks", 0)
        gl.set_int(f"{ax}.minorTicks", 0)
        gl.set_int(f"{ax}.showlabel", 0)
        gl.set_int(f"{ax}.label.show", 0)
        gl.set_int(f"{ax}.color", 1)
        gl.set_float(f"{ax}.thickness", 1.35)
    gl.set_int("clip", 1)

    gl.axis("x").title = job["x_title"]
    gl.axis("y").title = job["y_title"]
    for nm, title_txt in (("xb", job["x_title"]), ("yl", job["y_title"])):
        ob = gl.label(nm)
        if ob is not None:
            ob.text = title_txt
            ob.set_int("font", font_code)
            ob.set_float("fsize", float(job.get("title_pt", 13.5)))
            ob.set_int("bold", 0)
            ob.set_int("color", 1)
            ob.set_int("show", 1)
    op.lt_exec("doc -uw;")

    # 2-column borderless native Origin legend in top-left inside plot box
    n_ser = len(series)
    split = (n_ser + 1) // 2
    col1_lines = [f"\\l({i + 1}) {label_map.get(series[i]['name'], series[i]['name'])}" for i in range(split)]
    col2_lines = [f"\\l({i + 1}) {label_map.get(series[i]['name'], series[i]['name'])}" for i in range(split, n_ser)]

    pw = float(op.lt_float("page.width"))
    ph = float(op.lt_float("page.height"))
    leg_pt = float(job.get("legend_pt", 11.0))
    c1_x, c1_y = job.get("legend_col1_frac", [0.18, 0.065])
    c2_x, c2_y = job.get("legend_col2_frac", [0.42, 0.065])

    for lg_name, lines_list, fx, fy in (
        ("LegendCol1", col1_lines, c1_x, c1_y),
        ("LegendCol2", col2_lines, c2_x, c2_y),
    ):
        if not lines_list:
            continue
        gl.obj.LT_execute(f'label -n {lg_name} "tmp";')
        lg = gl.label(lg_name)
        lg.text = "\n".join(lines_list)
        lg.set_int("font", font_code)
        lg.set_float("fsize", leg_pt)
        lg.set_int("attach", 1)
        lg.set_int("color", 1)
        lg.set_int("background", 0)
        lg.set_int("frame", 0)
        lg.set_int("show", 1)
        gl.obj.LT_execute(
            f"{lg_name}.frame=0; {lg_name}.background=0; {lg_name}.halign=0; {lg_name}.showframe=0; doc -uw;"
        )
        lg.set_float("left", pw * fx)
        lg.set_float("top", ph * fy)
        op.lt_exec("doc -uw;")

    # Native text edit/readback/restore verification
    xb_test = gl.label("xb")
    orig_xb = xb_test.text
    xb_test.text = "Native text edit verified"
    if xb_test.text != "Native text edit verified":
        raise RuntimeError(f"Native text edit/readback failed for {graph_name}.")
    xb_test.text = orig_xb

    # Save, reopen, verify exact worksheet & graph snapshot
    sys.path.insert(0, str(RUN_DIR))
    from standalone_origin_export import snapshot

    target_opju = out_dir / result_name
    before = snapshot(op)
    if not op.save(str(target_opju)):
        raise RuntimeError(f"Origin failed to save {target_opju}")
    op.new(asksave=False)
    if not op.open(str(target_opju)):
        raise RuntimeError(f"Origin failed to reopen {target_opju}")
    after = snapshot(op)
    if json.dumps(before, sort_keys=True, allow_nan=True, default=str) != json.dumps(after, sort_keys=True, allow_nan=True, default=str):
        raise RuntimeError(f"State changed after save/reopen for {result_name}.")

    # Export ONLY requested formats
    g = op.find_graph(graph_name) or list(op.pages("g"))[0]
    g.activate()
    artifacts = []
    stem = Path(result_name).stem
    for ext in export_formats:
        out_img = out_dir / f"{stem}.{ext}"
        if not g.save_fig(str(out_img), width=width_px) or out_img.stat().st_size <= 0:
            raise RuntimeError(f"Origin export failed for {out_img}")
        artifacts.append({"path": str(out_img), "bytes": out_img.stat().st_size})

    if sha256_file(csv_path) != src_hash_before:
        raise RuntimeError(f"Source CSV hash changed unexpectedly: {csv_path}")

    return {
        "graph_name": graph_name,
        "result_project": str(target_opju),
        "result_project_bytes": target_opju.stat().st_size,
        "series_count": len(series),
        "artifacts": artifacts,
        "native_text_edit_test_passed": True,
        "project_reopened": True,
        "worksheet_and_graph_state_exact": True,
        "source_unchanged": True,
    }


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
        from standalone_origin_export import verify_launch_receipt

        verify_launch_receipt(cfg_path)
        import originpro as op

        if getattr(op, "oext", False):
            raise RuntimeError("Worker must run inside embedded Python of standalone Origin.")
        owns_process = True

        out_dir = Path(cfg["output_dir"]).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        export_formats = [f.lower().lstrip(".") for f in cfg.get("export_formats", ["png"])]
        width_px = int(cfg.get("width_px", 2400))

        results = []
        for job in cfg["jobs"]:
            stage = f"build_{job['graph_name']}"
            results.append(build_one_figure(op, job, out_dir, export_formats, width_px))

        report = {
            "status": "passed",
            "route": "standalone_origin_single_pass_embedded_python",
            "template": "multi_xy_curves_worker.py",
            "origin_version": op.lt_float("@V"),
            "results": results,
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
