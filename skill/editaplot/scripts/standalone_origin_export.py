"""Reopen/export an existing OPJU inside a dedicated standalone Origin process.

Copy this file and standalone-export-config.json into a new delivery folder.
Launch with Origin64.exe -h -rs run -pyf "<copied script>"; .
This is a post-render native-text recovery helper, not a general plot renderer.
"""
from pathlib import Path
import hashlib
import json
import os
import time
import traceback


def file_hash(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def read_config(path):
    path = Path(path).resolve()
    cfg = json.loads(path.read_text(encoding='utf-8-sig'))
    if cfg.get('dedicated_standalone_process') is not True:
        raise ValueError('Run only in a newly launched, owned standalone Origin process')
    source = Path(cfg['source_project']).resolve(strict=True)
    if not source.is_file() or source.suffix.lower() != '.opju':
        raise ValueError('source_project must be an existing OPJU')
    name = cfg.get('result_name', 'result.opju')
    if not isinstance(name, str) or Path(name).name != name or Path(name).suffix.lower() != '.opju':
        raise ValueError('result_name must be one OPJU filename, without a path')
    target = path.parent / name
    if target.resolve() == source:
        raise ValueError('Do not overwrite the source project')
    if target.exists():
        raise FileExistsError('Use a fresh result_name or a new output folder')
    width = cfg.get('width_px', 2400)
    if isinstance(width, bool) or not isinstance(width, int) or not 400 <= width <= 20000:
        raise ValueError('width_px must be an integer between 400 and 20000')
    graphs = cfg.get('graphs')
    if graphs is not None and (not isinstance(graphs, list) or not graphs or
                               not all(isinstance(n, str) and n for n in graphs)):
        raise ValueError('graphs must be omitted or contain graph short names')
    return cfg, source, target


def verify_launch_receipt(config_path, current_pid=None):
    """Reject accidental execution in an existing user-owned Origin session."""
    config_path = Path(config_path).resolve()
    receipt_path = config_path.parent / 'standalone-launch.json'
    deadline = time.monotonic() + 15
    while not receipt_path.exists():
        if time.monotonic() >= deadline:
            raise RuntimeError('No launch receipt after bounded startup wait')
        time.sleep(0.05)
    receipt = json.loads(receipt_path.read_text(encoding='utf-8'))
    if receipt.get('pid') != (os.getpid() if current_pid is None else current_pid):
        raise RuntimeError('Origin PID does not match the newly launched owned process')
    if receipt.get('config_sha256') != file_hash(config_path):
        raise RuntimeError('Launch receipt does not match this configuration')
    # One receipt cannot authorize a second invocation, even if an OS PID is later reused.
    with (config_path.parent / 'standalone-launch-consumed').open('x', encoding='utf-8') as handle:
        handle.write(str(receipt['pid']))


def snapshot(op):
    """Exact worksheet hashes and native graph state, without changing data."""
    tables = []
    for book in op.pages('w'):
        for sheet in book:
            cols = [sheet.to_list(j) for j in range(sheet.cols)]
            payload = json.dumps(cols, ensure_ascii=False, allow_nan=True,
                                 separators=(',', ':'), default=str).encode('utf-8')
            tables.append({'book': book.name, 'sheet': sheet.name, 'rows': sheet.rows,
                           'cols': sheet.cols, 'data_sha256': hashlib.sha256(payload).hexdigest()})
    graphs = []
    for graph in op.pages('g'):
        layers = []
        for layer in graph:
            axes = {}
            # Origin 2024's bundled originpro has no axis('y2'); use LabTalk properties.
            for axis in ['x', 'y', 'y2']:
                axes[axis] = {p: layer.get_float(axis + '.' + p)
                              for p in ['from', 'to', 'inc', 'type', 'ticks']}
            texts = []
            for obj in layer.obj.GraphObjects:
                try:
                    label = layer.label(obj.Name)
                    value = label.text
                    if isinstance(value, str) and value:
                        texts.append({'name': obj.Name, 'text': value,
                                      'font': label.get_int('font'),
                                      'size': label.get_float('fsize'),
                                      'position': {p: label.get_float(p) for p in ['attach', 'x', 'y', 'rotate', 'show']}})
                except (AttributeError, TypeError, RuntimeError):
                    continue  # Non-text decorations remain in the project.
            layers.append({'axes': axes,
                           'geometry': {p: layer.get_float(p) for p in ['unit', 'left', 'top', 'width', 'height']},
                           'plots': [{'range': p.lt_range(), 'color': p.color} for p in layer.plot_list()],
                           'texts': texts})
        graphs.append({'name': graph.name, 'page_inches': [graph.obj.GetWidth(), graph.obj.GetHeight()],
                       'layers': layers})
    return {'worksheets': tables, 'graphs': graphs}


def run(config_path=None):
    config_path = Path(config_path or Path(__file__).with_name('standalone-export-config.json')).resolve()
    out = config_path.parent
    op = None
    owns_process = False
    stage = 'validate_config'
    try:
        cfg, source, target = read_config(config_path)
        stage = 'validate_launch_ownership'
        verify_launch_receipt(config_path)
        import originpro as op
        if getattr(op, 'oext', False):
            raise RuntimeError('Use embedded Python in standalone Origin; external COM rendering is not this recovery route')
        owns_process = True
        stage = 'open_source'
        source_hash = file_hash(source)
        if not op.open(str(source), readonly=True):
            raise RuntimeError('Cannot open source project')
        before = snapshot(op)
        graph_names = cfg.get('graphs') or [g['name'] for g in before['graphs']]
        available = {g['name'] for g in before['graphs']}
        if not graph_names or not set(graph_names).issubset(available):
            raise ValueError('Selected graphs must exist in the source project')
        for name in graph_names:
            if Path(name).name != name or any(c in name for c in '<>:"/\\|?*'):
                raise ValueError('Graph short names must be usable as local filenames')
            for ext in ['png', 'pdf', 'tif']:
                if (out / (name + '.' + ext)).exists():
                    raise FileExistsError('Do not overwrite previously reviewed exports')
        edit_test = cfg.get('edit_test')
        if edit_test:
            stage = 'native_text_edit_test'
            graph = op.find_graph(edit_test['graph'])
            label = graph[int(edit_test['layer']) - 1].label(edit_test['name'])
            if label is None or not isinstance(label.text, str):
                raise ValueError('edit_test must identify a native text object')
            value = label.text
            label.text = 'Native text edit verified'
            if label.text != 'Native text edit verified':
                raise RuntimeError('Native text edit/readback failed')
            label.text = value
        stage = 'save_and_reopen'
        if not op.save(str(target)):
            raise RuntimeError('Cannot save result project')
        op.new(asksave=False)
        if not op.open(str(target)):
            raise RuntimeError('Cannot reopen result project')
        after = snapshot(op)
        if json.dumps(before, sort_keys=True, allow_nan=True, default=str) != json.dumps(after, sort_keys=True, allow_nan=True, default=str):
            raise RuntimeError('Worksheet values or graph/text state changed after save/reopen')
        stage = 'export'
        artifacts = []
        for name in graph_names:
            graph = op.find_graph(name)
            graph.activate()
            for ext in ['png', 'pdf', 'tif']:
                path = out / (name + '.' + ext)
                if not graph.save_fig(str(path), width=cfg.get('width_px', 2400)) or path.stat().st_size <= 0:
                    raise RuntimeError('Origin export failed: ' + name + '.' + ext)
                artifacts.append({'path': str(path), 'bytes': path.stat().st_size})
        if file_hash(source) != source_hash:
            raise RuntimeError('Source project was unexpectedly modified')
        report = {'status': 'passed', 'route': 'standalone_origin_embedded_python',
                  'source_project': str(source), 'source_sha256': source_hash,
                  'result_project': str(target), 'source_unchanged': True,
                  'project_reopened': True, 'worksheet_and_graph_state_exact': True,
                  'native_text_edit_test_passed': bool(edit_test),
                  'origin_version': op.lt_float('@V'), 'snapshot': after,
                  'artifacts': artifacts, 'visual_qa': 'pending'}
        (out / 'standalone-verify.json').write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
    except Exception:
        (out / 'standalone-error.json').write_text(json.dumps({'status': 'failed', 'stage': stage,
                     'error': traceback.format_exc()}, ensure_ascii=False, indent=2), encoding='utf-8')
        raise
    finally:
        if owns_process and op is not None:
            op.lt_exec('doc -s;exit;')  # Only this dedicated process, never a user-owned session.


if __name__ == '__main__':
    run()
