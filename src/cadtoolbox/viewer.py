"""Build a portable viewer with embedded repository files."""
from __future__ import annotations

import base64
import json
import re
import sysconfig
import zipfile
from pathlib import Path

EXTENSIONS = {'.stl', '.obj', '.3mf', '.ply', '.glb', '.gltf', '.step', '.stp',
              '.iges', '.igs', '.fcstd', '.scad', '.dxf', '.svg', '.png', '.jpg',
              '.jpeg', '.webp', '.gif', '.gcode', '.gco', '.nc'}
MARKER = re.compile(r'(<script id="embedded-data" type="application/json">).*?(</script>)', re.S)


def build(root: Path, output: Path, max_file_mb: float = 5, max_total_mb: float = 30):
    root = root.resolve()
    output = output.resolve()
    if not root.is_dir():
        raise ValueError(f'Not a directory: {root}')
    template = Path(__file__).resolve().parents[2] / 'viewer' / 'index.html'
    # Installed distributions include this resource alongside the package.
    if not template.exists():
        template = Path(sysconfig.get_path('data')) / 'share' / 'cad-toolbox' / 'index.html'
    source = template.read_text(encoding='utf-8')
    files, used = [], 0
    for path in sorted(root.rglob('*')):
        if not path.is_file() or path.is_symlink() or path.resolve() == output:
            continue
        rel = path.relative_to(root)
        if any(part.startswith('.') or part in {'node_modules', '__pycache__'} for part in rel.parts):
            continue
        if path.suffix.lower() not in EXTENSIONS:
            continue
        entry = {'path': rel.as_posix(), 'size': path.stat().st_size}
        payload = None
        if path.suffix.lower() == '.fcstd':
            try:
                with zipfile.ZipFile(path) as archive:
                    names = [n for n in archive.namelist() if n.lower().endswith('thumbnails/thumbnail.png')]
                    if names:
                        payload = archive.read(names[0])
                        entry['preview'] = 'image/png'
            except (zipfile.BadZipFile, OSError):
                pass
        elif path.stat().st_size <= max_file_mb * 1024 * 1024:
            payload = path.read_bytes()
        if payload is not None and len(payload) <= max_file_mb * 1024 * 1024 and used + len(payload) <= max_total_mb * 1024 * 1024:
            entry['base64'] = base64.b64encode(payload).decode('ascii')
            used += len(payload)
        files.append(entry)
    encoded = json.dumps({'files': files}, ensure_ascii=True, separators=(',', ':')).replace('<', '\\u003c')
    result, count = MARKER.subn(lambda m: m.group(1) + encoded + m.group(2), source, count=1)
    if count != 1:
        raise ValueError('Viewer template is missing its embedded-data marker')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(result, encoding='utf-8')
    return len(files), sum('base64' in f for f in files), used
