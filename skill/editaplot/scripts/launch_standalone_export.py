"""Launch the owned standalone worker under EditaPlot's existing Origin job slot."""
from pathlib import Path
import argparse
import json
import shutil
import subprocess
import sys
import time
import ctypes

from standalone_origin_export import read_config, file_hash


def close_owned_process(proc):
    """Cooperatively close only windows whose PID equals our Popen child; never force-kill."""
    user32 = ctypes.windll.user32
    callback_type = ctypes.WINFUNCTYPE(ctypes.c_bool, ctypes.c_void_p, ctypes.c_void_p)
    sent = set()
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
        raise RuntimeError(f'Owned Origin PID {proc.pid} needs attention; cooperative close did not finish. Stop this recovery; do not force-kill or relaunch.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--engine-home', required=True)
    parser.add_argument('--origin-exe', required=True)
    parser.add_argument('--config', required=True)
    args = parser.parse_args()
    config_path = Path(args.config).resolve(strict=True)
    if config_path.name != 'standalone-export-config.json':
        raise ValueError('Config must be named standalone-export-config.json in a new output folder')
    read_config(config_path)
    out = config_path.parent
    receipt = out / 'standalone-launch.json'
    if receipt.exists() or (out / 'standalone-launch-consumed').exists():
        raise FileExistsError('Use a new output folder for each standalone launch')
    if (out/'standalone-error.json').exists() or (out/'standalone-verify.json').exists():
        raise FileExistsError('Use a new output folder without stale result reports')
    exe = Path(args.origin_exe).resolve(strict=True)
    if exe.name.lower() != 'origin64.exe':
        raise ValueError('Use the Origin64.exe discovered by doctor')
    engine = Path(args.engine_home).resolve(strict=True)
    sys.path.insert(0, str(engine / 'src'))
    from origin_sciplot.origin_backend.execution_context import require_interactive_origin_context
    from origin_sciplot.origin_backend.job_queue import origin_job_slot
    require_interactive_origin_context()
    source_worker = Path(__file__).with_name('standalone_origin_export.py')
    worker = out / source_worker.name
    if worker.exists() and file_hash(worker) != file_hash(source_worker):
        raise FileExistsError('Existing worker differs; use a new output folder')
    if not worker.exists():
        shutil.copy2(source_worker, worker)

    def progress(wait):
        print(json.dumps({'stage': 'waiting_origin_job_slot', 'seconds': round(wait)}), flush=True)

    with origin_job_slot(job_kind='standalone_native_text_export', on_wait=progress,
                         wait_report_interval=30):
        startup = subprocess.STARTUPINFO()
        startup.dwFlags |= subprocess.STARTF_USESHOWWINDOW
        startup.wShowWindow = 0
        # Origin parses the raw remainder after -rs as LabTalk, not as one escaped argv item.
        if any(c in str(worker) for c in ['"', '\r', '\n']):
            raise ValueError('Worker path cannot contain quotes or line breaks')
        command = subprocess.list2cmdline([str(exe)]) + ' -h -rs run -pyf "' + str(worker) + '";'
        proc = subprocess.Popen(command, executable=str(exe), startupinfo=startup)
        try:
            temporary = receipt.with_suffix('.pending')
            temporary.write_text(json.dumps({'pid': proc.pid, 'config_sha256': file_hash(config_path)},
                                           indent=2), encoding='utf-8')
            temporary.replace(receipt)
        except BaseException:
            close_owned_process(proc)
            raise
        print(json.dumps({'stage': 'standalone_started', 'pid': proc.pid}), flush=True)
        next_progress = time.monotonic() + 30
        while proc.poll() is None:
            if (out/'standalone-error.json').exists():
                close_owned_process(proc)
                raise RuntimeError('Embedded worker failed; inspect standalone-error.json before any retry')
            if time.monotonic() >= next_progress:
                print(json.dumps({'stage': 'standalone_running', 'pid': proc.pid}), flush=True)
                next_progress = time.monotonic() + 30
            time.sleep(1)
        report_path = out / 'standalone-verify.json'
        if not report_path.exists():
            raise RuntimeError('No successful standalone report; preserve diagnostics, do not relaunch automatically')
        report = json.loads(report_path.read_text(encoding='utf-8'))
        if report.get('status') != 'passed':
            raise RuntimeError('Standalone verification failed')
        print(json.dumps({'stage': 'passed', 'report': str(report_path)}), flush=True)


if __name__ == '__main__':
    main()
