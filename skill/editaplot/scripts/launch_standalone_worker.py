"""Generic single-pass standalone Origin 2024+ embedded-Python launcher.

Coordinates with EditaPlot's existing interactive-context check and Origin job slot,
publishes a one-use PID + config SHA-256 receipt, launches one dedicated hidden
Origin64.exe process running the supplied embedded-Python worker, and waits cleanly.
"""
from __future__ import annotations

import argparse
import ctypes
import hashlib
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path


def file_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def close_owned_process(proc: subprocess.Popen) -> None:
    """Cooperatively close only windows belonging to proc.pid; never force-kill."""
    user32 = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    sent: set[int] = set()

    def close_window(hwnd, _):
        pid = ctypes.c_ulong()
        user32.GetWindowThreadProcessId(ctypes.c_void_p(hwnd), ctypes.byref(pid))
        if pid.value == proc.pid and hwnd not in sent:
            user32.PostMessageW(ctypes.c_void_p(hwnd), 0x0010, 0, 0)  # WM_CLOSE
            sent.add(hwnd)
        return True

    callback = callback_type(close_window)
    deadline = time.monotonic() + 30
    while proc.poll() is None and time.monotonic() < deadline:
        user32.EnumWindows(callback, 0)
        time.sleep(0.2)
    if proc.poll() is None:
        raise RuntimeError(
            f"Owned Origin PID {proc.pid} did not close cooperatively; stop recovery and do not force-kill."
        )


def resolve_engine_home(explicit: str | None) -> Path:
    if explicit:
        return Path(explicit).resolve(strict=True)
    local_cfg = Path(__file__).resolve().parent.parent / ".editaplot-local.json"
    if local_cfg.exists():
        data = json.loads(local_cfg.read_text(encoding="utf-8-sig"))
        if data.get("engine_home"):
            return Path(data["engine_home"]).resolve(strict=True)
    raise FileNotFoundError("Could not resolve engine_home; pass --engine-home.")


def _discover_origin_portably() -> Path | None:
    """Use EditaPlot's own read-only Origin discovery (works on any Windows PC)."""
    scripts_dir = str(Path(__file__).resolve().parent)
    if scripts_dir not in sys.path:
        sys.path.insert(0, scripts_dir)
    try:
        from editaplot_core import discover_origin_application

        info = discover_origin_application()
        if info.get("path"):
            p = Path(str(info["path"]))
            if p.exists() and p.name.lower() == "origin64.exe":
                return p.resolve(strict=True)
        for cand in info.get("installed_candidates") or []:
            if cand.get("path"):
                p = Path(str(cand["path"]))
                if p.exists() and p.name.lower() == "origin64.exe":
                    return p.resolve(strict=True)
    except Exception:
        pass
    return None


def resolve_origin_exe(explicit: str | None) -> Path:
    if explicit:
        exe = Path(explicit).resolve(strict=True)
    else:
        exe = _discover_origin_portably()
        if exe is None:
            raise FileNotFoundError(
                "Could not auto-discover Origin64.exe via EditaPlot doctor; pass --origin-exe explicitly."
            )
    if exe.name.lower() != "origin64.exe":
        raise ValueError("origin-exe must point to Origin64.exe")
    return exe


def _format_worker_error(err_path: Path) -> str:
    try:
        payload = json.loads(err_path.read_text(encoding="utf-8-sig"))
        stage = payload.get("stage", "unknown")
        err_txt = str(payload.get("error", "")).strip()
        return f"stage={stage}\n{err_txt}"
    except Exception:
        return err_path.read_text(encoding="utf-8", errors="replace").strip()


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Run a single-pass embedded-Python Origin worker under EditaPlot's safety slot."
    )
    parser.add_argument("--worker", required=True, help="Path to embedded-Python worker .py script")
    parser.add_argument("--config", required=True, help="Path to JSON config in a fresh run folder")
    parser.add_argument("--engine-home", default=None, help="Path to EditaPlot runtime directory")
    parser.add_argument("--origin-exe", default=None, help="Path to Origin64.exe discovered by doctor")
    parser.add_argument("--job-kind", default="standalone_custom_origin_render")
    args = parser.parse_args()

    worker_src = Path(args.worker).resolve(strict=True)
    config_path = Path(args.config).resolve(strict=True)
    run_dir = config_path.parent
    receipt = run_dir / "standalone-launch.json"
    if receipt.exists() or (run_dir / "standalone-launch-consumed").exists():
        raise FileExistsError("Use a fresh run folder for each standalone worker launch.")
    if (run_dir / "standalone-error.json").exists() or (run_dir / "standalone-verify.json").exists():
        raise FileExistsError("Run folder already contains stale report files.")

    engine = resolve_engine_home(args.engine_home)
    exe = resolve_origin_exe(args.origin_exe)

    sys.path.insert(0, str(engine / "src"))
    from origin_sciplot.origin_backend.execution_context import require_interactive_origin_context
    from origin_sciplot.origin_backend.job_queue import origin_job_slot

    require_interactive_origin_context()

    # Copy worker and helper into run_dir so embedded Origin Python has self-contained local imports
    worker_dst = run_dir / worker_src.name
    if worker_dst.resolve() != worker_src:
        shutil.copy2(worker_src, worker_dst)
    helper_src = Path(__file__).with_name("standalone_origin_export.py")
    helper_dst = run_dir / helper_src.name
    if helper_src.exists() and not helper_dst.exists():
        shutil.copy2(helper_src, helper_dst)

    if any(ch in str(worker_dst) for ch in ('"', "\r", "\n")):
        raise ValueError("Worker path cannot contain quotes or line breaks.")

    def on_wait(wait_sec: float) -> None:
        print(json.dumps({"stage": "waiting_origin_job_slot", "seconds": round(wait_sec)}), flush=True)

    with origin_job_slot(job_kind=args.job_kind, on_wait=on_wait, wait_report_interval=30):
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = 0
        # Pass config filename via worker-config-pointer so any config name works cleanly
        (run_dir / ".worker-config-name").write_text(config_path.name, encoding="utf-8")
        command = subprocess.list2cmdline([str(exe)]) + ' -h -rs run -pyf "' + str(worker_dst) + '";'
        proc = subprocess.Popen(command, executable=str(exe), startupinfo=startup)
        try:
            tmp_receipt = receipt.with_suffix(".pending")
            tmp_receipt.write_text(
                json.dumps({"pid": proc.pid, "config_sha256": file_hash(config_path)}, indent=2),
                encoding="utf-8",
            )
            tmp_receipt.replace(receipt)
        except BaseException:
            close_owned_process(proc)
            raise

        print(json.dumps({"stage": "standalone_worker_started", "pid": proc.pid}), flush=True)
        started_at = time.monotonic()
        next_ping = started_at + 30
        startup_timeout_sec = 45.0
        while proc.poll() is None:
            if (run_dir / "standalone-error.json").exists():
                err_path = run_dir / "standalone-error.json"
                details = _format_worker_error(err_path)
                print(f"[standalone-error.json]\n{details}", file=sys.stderr, flush=True)
                close_owned_process(proc)
                raise RuntimeError(f"Embedded worker failed ({err_path}):\n{details}")
            if (
                not (run_dir / "standalone-launch-consumed").exists()
                and time.monotonic() - started_at > startup_timeout_sec
            ):
                close_owned_process(proc)
                raise RuntimeError(
                    "Embedded worker never consumed launch receipt within 45s "
                    "(check for top-level import errors such as pandas/numpy in embedded Origin Python)."
                )
            if time.monotonic() >= next_ping:
                print(json.dumps({"stage": "standalone_worker_running", "pid": proc.pid}), flush=True)
                next_ping = time.monotonic() + 30
            time.sleep(0.5)

        report_path = run_dir / "standalone-verify.json"
        if not report_path.exists():
            err_path = run_dir / "standalone-error.json"
            if err_path.exists():
                details = _format_worker_error(err_path)
                print(f"[standalone-error.json]\n{details}", file=sys.stderr, flush=True)
                raise RuntimeError(
                    f"No standalone-verify.json produced after Origin exited ({err_path}):\n{details}"
                )
            raise RuntimeError("No standalone-verify.json produced after Origin exited.")
        report = json.loads(report_path.read_text(encoding="utf-8"))
        if report.get("status") != "passed":
            raise RuntimeError(f"Standalone worker verification failed: {report.get('status')}")
        print(json.dumps({"stage": "passed", "report": str(report_path)}), flush=True)


if __name__ == "__main__":
    main()
