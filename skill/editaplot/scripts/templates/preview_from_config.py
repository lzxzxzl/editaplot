"""Shared-config Matplotlib preview renderer for EditaPlot single-pass templates.

Reads the EXACT same worker-config.json used by Origin's single-pass templates
and reuses their strict paired-XY CSV validators so:
1. Bad/misaligned data rows are caught immediately before Origin ever starts;
2. Preview figures and final Origin OPJU/PNG figures stay aligned via one config;
3. Source data folders are checked read-only (refuses writing into source folders).

Run with EditaPlot's managed Python (.editaplot-venv\\Scripts\\python.exe).
"""
from __future__ import annotations

import argparse
import json
import math
import re
import shutil
import sys
from pathlib import Path
from typing import Any

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

TEMPLATES_DIR = Path(__file__).resolve().parent
sys.path.insert(0, str(TEMPLATES_DIR))
from multi_xy_curves_worker import load_origin_3header_csv
from nyquist_equal_aspect_worker import read_xy_csv


def origin_rich_to_mpl(text: str) -> str:
    """Translate common Origin rich-text escapes into Matplotlib math/plain text."""
    s = str(text)
    s = re.sub(r"\\-\(([^)]+)\)", r"$_{\1}$", s)
    s = re.sub(r"\\\+\(([^)]+)\)", r"$^{\1}$", s)
    s = s.replace(r"\g(W)", r"$\Omega$")
    s = re.sub(r"\\[bi]\(([^)]+)\)", r"\1", s)
    return s


def _is_inside(child: Path, parent: Path) -> bool:
    try:
        child.resolve().relative_to(parent.resolve())
        return True
    except ValueError:
        return False


def assert_not_writing_to_source_dirs(target_dirs: list[Path], source_files: list[Path]) -> None:
    """Prevent accidental writes into read-only source data folders."""
    src_parents = {p.resolve().parent for p in source_files}
    for td in target_dirs:
        td_res = td.resolve()
        for sp in src_parents:
            if td_res == sp or _is_inside(td_res, sp):
                raise ValueError(
                    f"禁止写入源数据目录或其子目录：输出路径 {td_res} 位于源数据目录 {sp} 内。"
                    "请将输出放到当前工作目录下的独立任务文件夹中。"
                )


def _make_ticks(v0: float, v1: float, step: float) -> list[float]:
    """Generate Origin-aligned major ticks (integer multiples of step inside [v0, v1])."""
    if step <= 0:
        return []
    eps = abs(step) * 1e-6
    first_idx = math.ceil((v0 - eps) / step)
    last_idx = math.floor((v1 + eps) / step)
    ticks = []
    for idx in range(first_idx, last_idx + 1):
        val = round(idx * step, 10)
        if abs(val) < eps:
            val = 0.0
        ticks.append(val)
    return ticks


def render_multi_xy_curves(cfg: dict[str, Any], preview_dir: Path, allow_source_dir: bool) -> dict[str, Any]:
    out_dir = Path(cfg["output_dir"]).resolve()
    jobs = list(cfg["jobs"])
    src_files = [Path(j["csv_path"]).resolve(strict=True) for j in jobs]
    if not allow_source_dir:
        assert_not_writing_to_source_dirs([preview_dir, out_dir], src_files)

    preview_dir.mkdir(parents=True, exist_ok=True)
    export_formats = [f.lower().lstrip(".") for f in cfg.get("export_formats", ["png"])]
    plt.rcParams["font.sans-serif"] = ["Arial", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    rendered: list[dict[str, Any]] = []
    for job in jobs:
        csv_path = Path(job["csv_path"]).resolve(strict=True)
        series = load_origin_3header_csv(csv_path)

        palette = list(job["palette"])
        label_map = dict(job.get("label_map") or {})
        page_w_cm, page_h_cm = job.get("page_cm", [14.5, 12.6])
        l_left, l_top, l_width, l_height = job.get("layer_box_pct", [15.5, 4.0, 81.0, 80.5])
        x0, x1, xs = job["x_limits"]
        y0, y1, ys = job["y_limits"]
        line_pt = float(job.get("line_pt", 2.0))
        tick_pt = float(job.get("tick_pt", 11.5))
        title_pt = float(job.get("title_pt", 13.5))
        leg_pt = float(job.get("legend_pt", 11.0))
        c1_x, c1_y = job.get("legend_col1_frac", [0.18, 0.065])
        c2_x, c2_y = job.get("legend_col2_frac", [0.42, 0.065])

        fig = plt.figure(figsize=(page_w_cm / 2.54, page_h_cm / 2.54), dpi=220, facecolor="white")
        ax = fig.add_axes(
            [
                l_left / 100.0,
                1.0 - (l_top + l_height) / 100.0,
                l_width / 100.0,
                l_height / 100.0,
            ]
        )
        ax.set_facecolor("white")

        handles = []
        labels = []
        series_stats = []
        for k, s in enumerate(series):
            col_hex = palette[k % len(palette)]
            disp_label = origin_rich_to_mpl(label_map.get(s["name"], s["name"]))
            (ln,) = ax.plot(s["x"], s["y"], color=col_hex, linewidth=line_pt, label=disp_label)
            handles.append(ln)
            labels.append(disp_label)
            series_stats.append(
                {
                    "name": s["name"],
                    "display_label": label_map.get(s["name"], s["name"]),
                    "n_points": len(s["x"]),
                    "x_range": [min(s["x"]), max(s["x"])],
                    "y_range": [min(s["y"]), max(s["y"])],
                }
            )

        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)
        xticks = _make_ticks(x0, x1, xs)
        yticks = _make_ticks(y0, y1, ys)
        if xticks:
            ax.set_xticks(xticks)
        if yticks:
            ax.set_yticks(yticks)
        ax.tick_params(
            axis="both",
            which="major",
            direction="in",
            length=5.0,
            width=1.35,
            labelsize=tick_pt,
            colors="black",
            top=False,
            right=False,
        )
        for sp in ax.spines.values():
            sp.set_linewidth(1.35)
            sp.set_color("black")
        ax.set_xlabel(origin_rich_to_mpl(job["x_title"]), fontsize=title_pt, color="black", labelpad=6)
        ax.set_ylabel(origin_rich_to_mpl(job["y_title"]), fontsize=title_pt, color="black", labelpad=6)
        ax.grid(False)

        split = (len(series) + 1) // 2
        if split > 0:
            fig.legend(
                handles[:split],
                labels[:split],
                loc="upper left",
                bbox_to_anchor=(c1_x, 1.0 - c1_y),
                bbox_transform=fig.transFigure,
                frameon=False,
                fontsize=leg_pt,
                handlelength=2.2,
                borderaxespad=0.0,
                labelspacing=0.45,
            )
        if split < len(series):
            fig.legend(
                handles[split:],
                labels[split:],
                loc="upper left",
                bbox_to_anchor=(c2_x, 1.0 - c2_y),
                bbox_transform=fig.transFigure,
                frameon=False,
                fontsize=leg_pt,
                handlelength=2.2,
                borderaxespad=0.0,
                labelspacing=0.45,
            )

        stem = Path(job["result_name"]).stem
        preview_png = preview_dir / f"{stem}_preview.png"
        fig.savefig(preview_png, dpi=220, facecolor="white")
        plt.close(fig)

        planned_files = [str(out_dir / job["result_name"])] + [
            str(out_dir / f"{stem}.{ext}") for ext in export_formats
        ]
        rendered.append(
            {
                "graph_name": job["graph_name"],
                "csv_path": str(csv_path),
                "preview_png": str(preview_png),
                "planned_formal_files": planned_files,
                "series": series_stats,
            }
        )

    return {
        "status": "preview_ready",
        "template": "multi_xy_curves",
        "output_dir": str(out_dir),
        "preview_dir": str(preview_dir),
        "jobs": rendered,
    }


def render_nyquist_equal_aspect(cfg: dict[str, Any], preview_dir: Path, allow_source_dir: bool) -> dict[str, Any]:
    out_dir = Path(cfg.get("output_dir") or preview_dir.parent / "output").resolve()
    series_defs = list(cfg["series"])
    src_files: list[Path] = []
    loaded: list[dict[str, Any]] = []
    for s in series_defs:
        m_path = Path(s["measured_csv"]).resolve(strict=True)
        src_files.append(m_path)
        mx, my = read_xy_csv(m_path, s["measured_x_col"], s["measured_y_col"])
        fx, fy = None, None
        if s.get("fit_csv"):
            f_path = Path(s["fit_csv"]).resolve(strict=True)
            src_files.append(f_path)
            fx, fy = read_xy_csv(f_path, s["fit_x_col"], s["fit_y_col"])
        loaded.append({"spec": s, "mx": mx, "my": my, "fx": fx, "fy": fy})

    if not allow_source_dir:
        assert_not_writing_to_source_dirs([preview_dir, out_dir], src_files)

    preview_dir.mkdir(parents=True, exist_ok=True)
    plt.rcParams["font.sans-serif"] = ["Arial", "DejaVu Sans"]
    plt.rcParams["axes.unicode_minus"] = False

    rendered: list[dict[str, Any]] = []
    for gcfg in cfg["graphs"]:
        gname = gcfg["name"]
        page_w_cm, page_h_cm = gcfg.get("page_cm", [16.0, 12.0])
        x0, x1, xs = gcfg["x_limits"]
        y0, y1, ys = gcfg["y_limits"]

        fig, ax = plt.subplots(figsize=(page_w_cm / 2.54, page_h_cm / 2.54), dpi=220, facecolor="white")
        for item in loaded:
            s = item["spec"]
            col = s["color"]
            lbl = origin_rich_to_mpl(s.get("label", s.get("name", "Series")))
            if item["fx"] is not None:
                ax.plot(item["fx"], item["fy"], color=col, linewidth=float(s.get("fit_width_pt", 1.8)), zorder=2)
            ax.scatter(
                item["mx"],
                item["my"],
                s=float(s.get("symbol_size", 6.0)) ** 2 * 0.6,
                facecolors="white" if s.get("open_symbol", False) else col,
                edgecolors=col,
                linewidths=1.0,
                label=lbl,
                zorder=3,
            )

        ax.set_xlim(x0, x1)
        ax.set_ylim(y0, y1)
        ax.set_aspect("equal", adjustable="box")
        xticks = _make_ticks(x0, x1, xs)
        yticks = _make_ticks(y0, y1, ys)
        if xticks:
            ax.set_xticks(xticks)
        if yticks:
            ax.set_yticks(yticks)
        ax.tick_params(direction="in", top=False, right=False, length=5.0, width=1.2)
        ax.set_xlabel(origin_rich_to_mpl(gcfg.get("x_title", "Z' (\\g(W))")), fontsize=12)
        ax.set_ylabel(origin_rich_to_mpl(gcfg.get("y_title", "-Z'' (\\g(W))")), fontsize=12)
        ax.legend(frameon=False, loc="upper left", fontsize=10)
        fig.tight_layout()

        preview_png = preview_dir / f"{gname}_preview.png"
        fig.savefig(preview_png, dpi=220, facecolor="white")
        plt.close(fig)
        rendered.append({"graph_name": gname, "preview_png": str(preview_png)})

    return {
        "status": "preview_ready",
        "template": "nyquist_equal_aspect",
        "output_dir": str(out_dir),
        "preview_dir": str(preview_dir),
        "graphs": rendered,
    }


DEFAULT_PALETTE_6 = [
    "#386386",
    "#678C6E",
    "#DB7D61",
    "#318C97",
    "#A97F3D",
    "#9E66C2",
]


def _nice_step(span: float, target_ticks: int = 5) -> float:
    if span <= 0:
        return 1.0
    raw = span / max(target_ticks, 2)
    exp = math.floor(math.log10(raw))
    base = 10.0 ** exp
    frac = raw / base
    for mult in (1.0, 2.0, 2.5, 5.0, 10.0):
        if frac <= mult + 1e-9:
            return round(mult * base, 10)
    return round(10.0 * base, 10)


def _auto_axis_limits(vals: list[float], *, is_y: bool) -> list[float]:
    vmin, vmax = min(vals), max(vals)
    span = vmax - vmin
    if span <= 0:
        span = abs(vmax) if vmax != 0 else 1.0
    step = _nice_step(span, target_ticks=5)
    # Keep tick count around 4..7
    n_ticks = span / step
    if n_ticks > 7.2:
        step = _nice_step(span, target_ticks=4)
    elif n_ticks < 3.2:
        step = _nice_step(span, target_ticks=6)
    pad_lo = span * 0.05
    pad_hi = span * (0.14 if is_y else 0.06)
    lo = vmin - pad_lo
    hi = vmax + pad_hi
    if vmin >= 0 and lo < 0 and abs(lo) < step * 0.35:
        lo = round(-step * 0.25 if is_y else -step * 0.28, 6)
    return [round(lo, 6), round(hi, 6), round(step, 10)]


def _format_axis_title(lname: str, unit: str) -> str:
    txt = lname.strip()
    if txt:
        # Sentence-case standard multi-word English labels while preserving acronyms
        words = txt.split()
        norm = [words[0]]
        for w in words[1:]:
            norm.append(w.lower() if (w[0].isupper() and w[1:].islower()) else w)
        txt = " ".join(norm)
    unit = unit.strip()
    if unit and f"({unit})" not in txt:
        return f"{txt} ({unit})" if txt else f"({unit})"
    return txt


def _format_origin_label(name: str) -> str:
    # Auto-subscript embedded sample digits like PB10ML -> PB\-(10)ML, leave "Cycle 1" intact
    s = name.strip()
    if " " not in s and re.fullmatch(r"[A-Za-z]+\d+[A-Za-z]+", s):
        return re.sub(r"(\d+)", r"\\-(\1)", s)
    return s


def _safe_ascii_name(stem: str, idx: int) -> str:
    cleaned = re.sub(r"[^A-Za-z0-9]+", "", stem)
    if not cleaned or not cleaned[0].isalpha():
        cleaned = f"Fig{idx + 1}{cleaned}"
    return cleaned[:20]


def build_auto_multi_xy_config(
    csv_paths: list[Path],
    task_dir: Path,
    *,
    palette: list[str] | None = None,
    line_pt: float | None = None,
    export_formats: list[str] | None = None,
    width_px: int = 2400,
) -> dict[str, Any]:
    out_dir = (task_dir / "output").resolve()
    pal = list(palette or DEFAULT_PALETTE_6)
    fmts = [f.lower().lstrip(".") for f in (export_formats or ["png"])]
    jobs: list[dict[str, Any]] = []

    for idx, raw_p in enumerate(csv_paths):
        csv_path = raw_p.resolve(strict=True)
        series = load_origin_3header_csv(csv_path)
        all_x = [v for s in series for v in s["x"]]
        all_y = [v for s in series for v in s["y"]]
        is_cyclic = any("cycle" in s["name"].lower() for s in series)
        job_line_pt = float(line_pt) if line_pt is not None else (1.6 if is_cyclic else 2.0)

        stem = csv_path.stem
        # Strip leading numeric ordering prefix like "03_" for cleaner output names
        clean_stem = re.sub(r"^\d+_", "", stem) or stem
        gname = _safe_ascii_name(clean_stem, idx)
        bname = f"{gname[:14]}Data"
        label_map = {s["name"]: _format_origin_label(s["name"]) for s in series}

        jobs.append(
            {
                "graph_name": gname,
                "book_name": bname,
                "result_name": f"{clean_stem}.opju",
                "csv_path": str(csv_path),
                "palette": pal,
                "label_map": label_map,
                "page_cm": [14.5, 12.6],
                "layer_box_pct": [15.5, 4.0, 81.0, 80.5],
                "x_limits": _auto_axis_limits(all_x, is_y=False),
                "y_limits": _auto_axis_limits(all_y, is_y=True),
                "x_title": _format_axis_title(series[0]["x_lname"], series[0]["x_unit"]),
                "y_title": _format_axis_title(series[0]["y_lname"], series[0]["y_unit"]),
                "line_pt": job_line_pt,
                "tick_pt": 11.5,
                "title_pt": 13.5,
                "legend_pt": 11.0,
                "legend_col1_frac": [0.18, 0.065],
                "legend_col2_frac": [0.43, 0.065],
            }
        )

    return {
        "output_dir": str(out_dir),
        "export_formats": fmts,
        "width_px": int(width_px),
        "jobs": jobs,
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description=(
            "Render preview PNG(s) from worker-config.json, OR one-shot validate CSVs, "
            "auto-generate worker-config.json, and render previews in a single command."
        )
    )
    parser.add_argument("--config", default=None, help="Path to existing worker-config.json")
    parser.add_argument(
        "--auto-multi-xy",
        action="store_true",
        help="One-shot mode: validate Origin 3-header CSV(s), write worker-config.json, and render previews.",
    )
    parser.add_argument("--csv", nargs="+", default=None, help="One or more CSV paths for --auto-multi-xy")
    parser.add_argument("--task-dir", default=None, help="Task folder inside current workspace for --auto-multi-xy")
    parser.add_argument("--line-pt", type=float, default=None, help="Optional line width override (pt)")
    parser.add_argument("--palette", nargs="+", default=None, help="Optional HEX color list override")
    parser.add_argument(
        "--export-formats",
        nargs="+",
        default=["png"],
        help="Planned formal export formats saved into worker-config.json (default: png)",
    )
    parser.add_argument(
        "--stage-dir",
        default=None,
        help="Optional directory (e.g. artifact dir) to also copy preview PNGs into for immediate display.",
    )
    parser.add_argument(
        "--template",
        choices=["auto", "multi_xy_curves", "nyquist_equal_aspect"],
        default="auto",
        help="Template schema (default: auto-detect from config)",
    )
    parser.add_argument(
        "--preview-dir",
        default=None,
        help="Directory for preview PNGs (default: <config_dir>/preview)",
    )
    parser.add_argument(
        "--allow-source-dir",
        action="store_true",
        help="Disable the safety guard that forbids writing into source data directories.",
    )
    args = parser.parse_args()

    if args.auto_multi_xy:
        if not args.csv or not args.task_dir:
            raise ValueError("--auto-multi-xy requires both --task-dir and at least one --csv.")
        task_dir = Path(args.task_dir).resolve()
        csv_paths = [Path(p).resolve(strict=True) for p in args.csv]
        preview_dir = Path(args.preview_dir).resolve() if args.preview_dir else (task_dir / "preview").resolve()
        if not args.allow_source_dir:
            assert_not_writing_to_source_dirs([task_dir, preview_dir, task_dir / "output"], csv_paths)
        cfg = build_auto_multi_xy_config(
            csv_paths,
            task_dir,
            palette=args.palette,
            line_pt=args.line_pt,
            export_formats=args.export_formats,
        )
        task_dir.mkdir(parents=True, exist_ok=True)
        cfg_path = task_dir / "worker-config.json"
        cfg_path.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding="utf-8")
        summary = render_multi_xy_curves(cfg, preview_dir, args.allow_source_dir)
        summary["config_path"] = str(cfg_path)
    else:
        if not args.config:
            raise ValueError("Provide --config <worker-config.json> or use --auto-multi-xy.")
        cfg_path = Path(args.config).resolve(strict=True)
        cfg = json.loads(cfg_path.read_text(encoding="utf-8-sig"))
        preview_dir = Path(args.preview_dir).resolve() if args.preview_dir else (cfg_path.parent / "preview").resolve()

        tpl = args.template
        if tpl == "auto":
            if "jobs" in cfg:
                tpl = "multi_xy_curves"
            elif "graphs" in cfg and "series" in cfg:
                tpl = "nyquist_equal_aspect"
            else:
                raise ValueError("Cannot auto-detect template from config; specify --template explicitly.")

        if tpl == "multi_xy_curves":
            summary = render_multi_xy_curves(cfg, preview_dir, args.allow_source_dir)
        else:
            summary = render_nyquist_equal_aspect(cfg, preview_dir, args.allow_source_dir)
        summary["config_path"] = str(cfg_path)

    if args.stage_dir:
        stage_dir = Path(args.stage_dir).resolve()
        stage_dir.mkdir(parents=True, exist_ok=True)
        staged: list[str] = []
        items = summary.get("jobs") or summary.get("graphs") or []
        for item in items:
            src_png = Path(item["preview_png"])
            dst_png = stage_dir / src_png.name
            if src_png.resolve() != dst_png.resolve():
                shutil.copy2(src_png, dst_png)
            item["staged_preview_png"] = str(dst_png)
            staged.append(str(dst_png))
        summary["staged_previews"] = staged

    print(json.dumps(summary, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
