"""Single-pass embedded-Python Origin template: equal-aspect Nyquist EIS plots
(measured scatter + optional continuous fit curves, borderless native legend,
optional zoom graph, strict 1 Ohm physical X/Y length ratio check < 0.2%).

Pure stdlib + originpro only (no pandas/numpy) for Origin 2024 embedded Python.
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


def read_xy_csv(path: Path, x_col: str, y_col: str) -> tuple[list[float], list[float]]:
    """Strictly read paired X/Y columns from a headered CSV without X/Y desync."""
    xs: list[float] = []
    ys: list[float] = []
    errors: list[str] = []
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        reader = csv.DictReader(f)
        fields = list(reader.fieldnames or [])
        missing_cols = [c for c in (x_col, y_col) if c not in fields]
        if missing_cols:
            raise ValueError(
                f"文件 {path.name} 缺少所需列 {missing_cols}（可用列：{fields}）。"
            )
        for row_idx, row in enumerate(reader):
            csv_line = row_idx + 2  # 1-based CSV line number after header row
            sx = (row.get(x_col) or "").strip()
            sy = (row.get(y_col) or "").strip()
            if sx == "" and sy == "":
                continue
            if sx == "" or sy == "":
                errors.append(
                    f"文件 {path.name} 第 {csv_line} 行，列 ({x_col}, {y_col}) 缺失半边数据：X={sx!r}, Y={sy!r}"
                )
                continue
            try:
                xv = float(sx)
            except ValueError:
                errors.append(
                    f"文件 {path.name} 第 {csv_line} 行，列 '{x_col}' 的 X 值无效：{sx!r}（同行为 {y_col}={sy!r}）"
                )
                continue
            try:
                yv = float(sy)
            except ValueError:
                errors.append(
                    f"文件 {path.name} 第 {csv_line} 行，列 '{y_col}' 的 Y 值无效：{sy!r}（同行为 {x_col}={sx!r}）"
                )
                continue
            if not (math.isfinite(xv) and math.isfinite(yv)):
                errors.append(
                    f"文件 {path.name} 第 {csv_line} 行，列 ({x_col}, {y_col}) 含非有限数值：X={sx!r}, Y={sy!r}"
                )
                continue
            xs.append(xv)
            ys.append(yv)

    if not xs and not errors:
        errors.append(f"文件 {path.name} 的列 ({x_col}, {y_col}) 没有读取到任何有效 X/Y 数据点。")
    if errors:
        preview_errs = "\n  - ".join(errors[:10])
        more = f"\n  ...（其余 {len(errors) - 10} 处同类错误已省略）" if len(errors) > 10 else ""
        raise ValueError(
            f"数据校验未通过（共发现 {len(errors)} 处异常，已阻止绘图以防数据错位）：\n  - {preview_errs}{more}"
        )
    return xs, ys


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
        source_hashes: dict[str, str] = {}
        series_defs = list(cfg["series"])
        loaded_series: list[dict[str, Any]] = []
        for idx, s in enumerate(series_defs):
            m_path = Path(s["measured_csv"]).resolve(strict=True)
            source_hashes[str(m_path)] = sha256_file(m_path)
            mx, my = read_xy_csv(m_path, s["measured_x_col"], s["measured_y_col"])
            fx, fy = None, None
            if s.get("fit_csv"):
                f_path = Path(s["fit_csv"]).resolve(strict=True)
                source_hashes[str(f_path)] = sha256_file(f_path)
                fx, fy = read_xy_csv(f_path, s["fit_x_col"], s["fit_y_col"])
            loaded_series.append({"idx": idx, "spec": s, "mx": mx, "my": my, "fx": fx, "fy": fy})

        out_dir = Path(cfg.get("output_dir") or RUN_DIR).resolve()
        out_dir.mkdir(parents=True, exist_ok=True)
        result_name = cfg.get("result_name", "nyquist.opju")
        export_formats = [f.lower().lstrip(".") for f in cfg.get("export_formats", ["png"])]
        width_px = int(cfg.get("width_px", 2400))

        stage = "build_workbooks"
        op.new(asksave=False)
        wb_m = op.new_book("w", lname="Measured")
        wb_m.name = "Measured"
        has_fits = any(item["fx"] is not None for item in loaded_series)
        wb_f = op.new_book("w", lname="Fits") if has_fits else None
        if wb_f is not None:
            wb_f.name = "Fits"

        fit_sheet_used = False
        for item in loaded_series:
            i = item["idx"]
            s = item["spec"]
            sname = f"S{i + 1}"
            ws_m = wb_m[0] if i == 0 else wb_m.add_sheet(name=sname)
            ws_m.name = sname
            ws_m.cols = 2
            ws_m.from_list(0, item["mx"], lname=s["measured_x_col"], axis="X")
            ws_m.from_list(1, item["my"], lname=s["measured_y_col"], axis="Y")
            item["ws_m"] = ws_m
            if item["fx"] is not None and wb_f is not None:
                ws_f = wb_f[0] if not fit_sheet_used else wb_f.add_sheet(name=sname)
                fit_sheet_used = True
                ws_f.name = sname
                ws_f.cols = 2
                ws_f.from_list(0, item["fx"], lname=s["fit_x_col"], axis="X")
                ws_f.from_list(1, item["fy"], lname=s["fit_y_col"], axis="Y")
                item["ws_f"] = ws_f
            else:
                item["ws_f"] = None

        stage = "build_graphs"
        font_code = int(round(float(op.lt_float("font(Arial)"))))
        aspect_checks: dict[str, float] = {}
        graph_names: list[str] = []

        for gcfg in cfg["graphs"]:
            gname = gcfg["name"]
            graph_names.append(gname)
            g = op.new_graph(lname=gname, template="Origin")
            g.name = gname
            g.activate()
            page_w_cm, page_h_cm = gcfg.get("page_cm", [24.0, 24.0])
            op.lt_exec("page.updatetoprinter=0;page.kar=0;page.autosize=0;")
            g.obj.PutWidth(page_w_cm / 2.54)
            g.obj.PutHeight(page_h_cm / 2.54)
            g.set_int("background", op.ocolor("#FFFFFF"))

            gl = g[0]
            gl.activate()
            op.lt_exec("layer.unit=1;layer.fixed=1;layer.factor=1;")
            left, top, width, height = gcfg.get("layer_box_pct", [15.0, 6.0, 80.0, 80.0])
            for k, v in zip(("left", "top", "width", "height"), (left, top, width, height)):
                gl.set_float(k, float(v))

            fit_count = 0
            for item in loaded_series:
                if item["ws_f"] is not None:
                    p = gl.add_plot(item["ws_f"], colx=0, coly=1, type=200)
                    p.color = item["spec"]["color"]
                    fit_count += 1
                    gl.set_float(f"plot{fit_count}.line.width", float(gcfg.get("fit_line_pt", 2.0)))

            first_meas_idx = fit_count + 1
            for item in loaded_series:
                p = gl.add_plot(item["ws_m"], colx=0, coly=1, type=201)
                p.color = item["spec"]["color"]
                p.symbol_kind = int(gcfg.get("symbol_kind", 2))
                p.symbol_size = float(gcfg.get("symbol_size", 6.0))

            tick_style = int(gcfg.get("tick_style", 1))
            for a in ("x", "y"):
                for k, v in (
                    ("showAxes", 3), ("showLabels", 1), ("showlabel", 1), ("showGrids", 0),
                    ("atZero", 0), ("ticks", tick_style), ("minorTicks", 0),
                    ("label.font", font_code), ("label.color", 1), ("label.bold", 0), ("color", 1),
                ):
                    gl.set_int(f"{a}.{k}", v)
                gl.set_float(f"{a}.label.pt", float(gcfg.get("tick_pt", 18.0)))
                gl.set_float(f"{a}.label.rotate", 0.0)
                gl.set_float(f"{a}.thickness", 1.8)
                gl.set_float(f"{a}.ticklength", 7.0)
            for a in ("x2", "y2"):
                gl.set_int(f"{a}.ticks", 0)
                gl.set_int(f"{a}.showlabel", 0)
                gl.set_int(f"{a}.color", 1)
                gl.set_float(f"{a}.thickness", 1.8)

            gl.axis("x").title = gcfg.get("x_title", "Z' (\\g(W))")
            gl.axis("y").title = gcfg.get("y_title", "-Z'' (\\g(W))")
            for nm in ("xb", "yl"):
                ob = gl.label(nm)
                if ob is not None:
                    ob.set_int("font", font_code)
                    ob.set_float("fsize", float(gcfg.get("title_pt", 20.0)))
                    ob.set_int("show", 1)
            for nm in ("xt", "yr", "XT", "YR"):
                ob = gl.label(nm)
                if ob is not None:
                    ob.set_int("show", 0)

            x0, x1, xs = gcfg["x_limits"]
            y0, y1, ys = gcfg["y_limits"]
            gl.set_xlim(x0, x1, xs)
            gl.set_ylim(y0, y1, ys)
            gl.set_int("x.rescale", 1)
            gl.set_int("y.rescale", 1)
            gl.set_int("clip", 1)

            leg_text = "\n".join(f"\\l({first_meas_idx + k}) {item['spec']['label']}" for k, item in enumerate(loaded_series))
            lg = gl.label("Legend") or gl.label("legend")
            if lg is None:
                gl.obj.LT_execute('label -n Legend "tmp";')
                lg = gl.label("Legend")
            lg.text = leg_text
            lg.set_int("font", font_code)
            lg.set_float("fsize", float(gcfg.get("legend_pt", 18.0)))
            lg.set_int("attach", 1)
            lg.set_int("color", 1)
            lg.set_int("background", 0)
            lg.set_int("frame", 0)
            lg.set_int("show", 1)
            gl.obj.LT_execute("Legend.frame=0; Legend.background=0; Legend.halign=0; Legend.showframe=0; doc -uw;")
            pw, ph = op.lt_float("page.width"), op.lt_float("page.height")
            lx_f, ly_f = gcfg.get("legend_pos_frac", [0.17, 0.08])
            lg.set_float("left", pw * lx_f)
            lg.set_float("top", ph * ly_f)
            op.lt_exec("doc -uw;")

            ratio = (g.obj.GetWidth() * gl.get_float("width") / (x1 - x0)) / (
                g.obj.GetHeight() * gl.get_float("height") / (y1 - y0)
            )
            aspect_checks[gname] = round(float(ratio), 6)
            if gcfg.get("equal_aspect", True) and abs(ratio - 1.0) >= 0.002:
                raise RuntimeError(f"Nyquist equal-aspect check failed for {gname}: ratio={ratio:.5f}")

        stage = "native_text_edit_test"
        g0 = op.find_graph(graph_names[0])
        test_lbl = g0[0].label("xb")
        orig = test_lbl.text
        test_lbl.text = "Native text edit verified"
        if test_lbl.text != "Native text edit verified":
            raise RuntimeError("Native text edit/readback failed.")
        test_lbl.text = orig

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

        stage = "export"
        artifacts = []
        for gname in graph_names:
            g = op.find_graph(gname)
            g.activate()
            for ext in export_formats:
                out_img = out_dir / f"{gname}.{ext}"
                if not g.save_fig(str(out_img), width=width_px) or out_img.stat().st_size <= 0:
                    raise RuntimeError(f"Origin export failed for {out_img}")
                artifacts.append({"path": str(out_img), "bytes": out_img.stat().st_size})

        for p_str, old_h in source_hashes.items():
            if sha256_file(Path(p_str)) != old_h:
                raise RuntimeError(f"Source file changed unexpectedly: {p_str}")

        report = {
            "status": "passed",
            "route": "standalone_origin_single_pass_embedded_python",
            "template": "nyquist_equal_aspect_worker.py",
            "origin_version": op.lt_float("@V"),
            "result_project": str(target_opju),
            "aspect_ratios": aspect_checks,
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
