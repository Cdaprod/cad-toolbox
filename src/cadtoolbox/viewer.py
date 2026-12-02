"""Build portable, offline HTML previews from recursively discovered CAD files.

The resulting HTML is self-contained. Files are compressed *inside* the HTML;
large original mesh files are neither modified nor uploaded elsewhere.
"""
from __future__ import annotations

import base64
import hashlib
import json
import re
import sysconfig
import zipfile
import zlib
from pathlib import Path

EXTENSIONS = {'.stl', '.obj', '.3mf', '.ply', '.glb', '.gltf', '.step', '.stp',
              '.iges', '.igs', '.fcstd', '.scad', '.dxf', '.svg', '.png', '.jpg',
              '.jpeg', '.webp', '.gif', '.bmp', '.avif', '.gcode', '.gco', '.nc'}
MARKER = re.compile(r'(<script id="embedded-data" type="application/json">).*?(</script>)', re.S)


def _priority(path: Path) -> tuple[int, int, str]:
    """Reserve the budget for named assembly/part exports before example presets."""
    stem = path.stem.lower()
    primary = any(word in stem for word in ('assembly', 'enclosure', 'top', 'bottom', 'stencil'))
    return (0 if primary else 1 if path.suffix.lower() in {'.3mf', '.stl', '.glb', '.obj'} else 2,
            0 if path.suffix.lower() == '.stl' else 1, path.as_posix().lower())


def _thumbnail(path: Path) -> bytes | None:
    try:
        with zipfile.ZipFile(path) as archive:
            names = [n for n in archive.namelist()
                     if n.lower().endswith('thumbnails/thumbnail.png')]
            if names:
                return archive.read(names[0])
    except (zipfile.BadZipFile, OSError, RuntimeError, ValueError):
        pass
    return None


def build(root: Path, output: Path, max_file_mb: float = 32, max_total_mb: float = 30):
    """Build a single-file viewer. Limits apply to raw input and stored payloads.

    Existing callers receive (number indexed, number embedded, stored bytes).
    zlib/DEFLATE is used only when worthwhile; the runtime unpacks it through
    the native browser DecompressionStream API with no CDN or runtime files.
    """
    root = root.resolve()
    output = output.resolve()
    if not root.is_dir():
        raise ValueError(f'Not a directory: {root}')
    if max_file_mb <= 0 or max_total_mb <= 0:
        raise ValueError('Embedding budgets must be positive')
    template = Path(__file__).resolve().parents[2] / 'viewer' / 'index.html'
    if not template.exists():
        template = Path(sysconfig.get_path('data')) / 'share' / 'cad-toolbox' / 'index.html'
    source = template.read_text(encoding='utf-8')
    candidate_paths = []
    for path in root.rglob('*'):
        if not path.is_file() or path.is_symlink() or path.resolve() == output:
            continue
        rel = path.relative_to(root)
        if any(part.startswith('.') or part in {'node_modules', '__pycache__'} for part in rel.parts):
            continue
        if path.suffix.lower() in EXTENSIONS:
            candidate_paths.append((rel, path))
    candidate_paths.sort(key=lambda pair: _priority(pair[0]))
    available = {rel.as_posix().lower(): rel.as_posix() for rel, _ in candidate_paths}

    files: list[dict] = []
    used = 0
    fingerprints: dict[str, str] = {}
    file_limit = max_file_mb * 1024 * 1024
    total_limit = max_total_mb * 1024 * 1024
    for rel, path in candidate_paths:
        size = path.stat().st_size
        entry: dict = {'path': rel.as_posix(), 'size': size}
        if path.suffix.lower() in {'.step', '.stp', '.iges', '.igs'}:
            # A B-rep needs a CAD kernel; associate existing mesh previews without pretending
            # that the browser can directly tessellate STEP/IGES files.
            for directory in (rel.parent, Path('exports')):
                for suffix in ('.stl', '.3mf', '.glb', '.obj', '.ply'):
                    candidate = (directory / (rel.stem + suffix)).as_posix().lower()
                    if candidate in available:
                        entry['proxy'] = available[candidate]
                        break
                if 'proxy' in entry:
                    break
        payload: bytes | None = None
        if path.suffix.lower() == '.fcstd':
            payload = _thumbnail(path)
            if payload is None:
                entry['unavailable_reason'] = 'No embedded FreeCAD thumbnail. Export an STL or image preview.'
            else:
                entry['preview'] = 'image/png'
        elif path.suffix.lower() in {'.step', '.stp', '.iges', '.igs'}:
            # Embedding native B-rep bytes would consume space but cannot be rendered
            # by our browser runtime. Keep the source indexed and use an existing mesh proxy.
            entry['unavailable_reason'] = ('Native B-rep viewing requires a CAD-kernel conversion; '
                                           'export a same-stem STL/3MF/GLB preview.' if 'proxy' not in entry
                                           else 'Using existing mesh preview instead of native B-rep bytes.')
        elif size > file_limit:
            entry['unavailable_reason'] = 'Source exceeds the configured per-file embedding limit.'
        else:
            payload = path.read_bytes()
        if payload is not None:
            # Preserve lossless original mesh bytes; zlib is a transport encoding, not remeshing.
            fingerprint = hashlib.sha256(payload).hexdigest()
            if fingerprint in fingerprints:
                entry['ref'] = fingerprints[fingerprint]
            else:
                packed = zlib.compress(payload, 6) if len(payload) >= 4096 else payload
                compressed = len(packed) < len(payload) * 0.90
                data = packed if compressed else payload
                if len(data) > total_limit - used:
                    entry['unavailable_reason'] = 'Portable HTML embedding budget exhausted.'
                else:
                    entry['base64'] = base64.b64encode(data).decode('ascii')
                    if compressed:
                        entry['compression'] = 'deflate'
                    entry['embedded_bytes'] = len(data)
                    used += len(data)
                    fingerprints[fingerprint] = rel.as_posix()
        files.append(entry)
    files.sort(key=lambda item: item['path'].lower())
    encoded = json.dumps({'files': files}, ensure_ascii=True, separators=(',', ':'))
    encoded = encoded.replace('<', '\\u003c').replace('>', '\\u003e').replace('&', '\\u0026')
    result, count = MARKER.subn(lambda match: match.group(1) + encoded + match.group(2), source, count=1)
    if count != 1:
        raise ValueError('Viewer template is missing its embedded-data marker')
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(result, encoding='utf-8')
    return len(files), sum('base64' in entry or 'ref' in entry for entry in files), used
