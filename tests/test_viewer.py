import base64
import json
import re
import zipfile

from cadtoolbox.viewer import build


def test_build_indexes_recursively_and_embeds_with_limits(tmp_path):
    (tmp_path / 'cad').mkdir()
    (tmp_path / 'cad' / 'part.stl').write_bytes(b'mesh')
    (tmp_path / 'cad' / 'large.stl').write_bytes(b'x' * 100)
    (tmp_path / 'cad' / 'hidden.txt').write_text('ignored')
    with zipfile.ZipFile(tmp_path / 'cad' / 'part.FCStd', 'w') as z:
        z.writestr('thumbnails/Thumbnail.png', b'png')
    output = tmp_path / 'viewer' / 'index.html'
    count, embedded, _ = build(tmp_path, output, max_file_mb=0.00001)
    text = output.read_text()
    manifest = json.loads(re.search(r'<script id="embedded-data" type="application/json">(.*?)</script>', text).group(1))
    entries = {item['path']: item for item in manifest['files']}
    assert count == 3 and embedded == 2
    assert base64.b64decode(entries['cad/part.stl']['base64']) == b'mesh'
    assert entries['cad/part.FCStd']['preview'] == 'image/png'
    assert 'base64' not in entries['cad/large.stl']
    assert build(tmp_path, output, max_file_mb=0.00001)[0] == 3


def test_large_stl_compresses_losslessly_into_portable_html(tmp_path):
    import zlib
    (tmp_path / 'exports').mkdir()
    raw = b'solid mesh\n' + b'0 1 2 3 4 5 6 7 8\n' * 100000
    (tmp_path / 'exports' / 'doesbot_enclosure_top.stl').write_bytes(raw)
    output = tmp_path / 'viewer' / 'index.html'
    count, embedded, used = build(tmp_path, output)
    data = json.loads(re.search(r'<script id="embedded-data" type="application/json">(.*?)</script>',
                                output.read_text(), re.S).group(1))['files'][0]
    assert (count, embedded) == (1, 1)
    assert used < len(raw) / 10
    assert data['compression'] == 'deflate'
    assert zlib.decompress(base64.b64decode(data['base64'])) == raw
    assert 'DecompressionStream("deflate")' in output.read_text()


def test_duplicate_files_are_not_embedded_twice(tmp_path):
    (tmp_path / 'exports').mkdir()
    raw = b'identical mesh bytes'
    (tmp_path / 'exports' / 'base.stl').write_bytes(raw)
    (tmp_path / 'exports' / 'doesbot_enclosure_bottom.stl').write_bytes(raw)
    output = tmp_path / 'viewer' / 'index.html'
    count, embedded, used = build(tmp_path, output)
    files = json.loads(re.search(r'<script id="embedded-data" type="application/json">(.*?)</script>',
                                 output.read_text(), re.S).group(1))['files']
    assert (count, embedded, used) == (2, 2, len(raw))
    assert next(e for e in files if e['path'].endswith('base.stl'))['ref'] == 'exports/doesbot_enclosure_bottom.stl'


def test_file_limit_and_missing_thumbnail_give_specific_reasons(tmp_path):
    with zipfile.ZipFile(tmp_path / 'missing.FCStd', 'w') as z:
        z.writestr('Document.xml', '<Document/>')
    (tmp_path / 'large.stl').write_bytes(b'x' * 100)
    output = tmp_path / 'viewer' / 'index.html'
    build(tmp_path, output, max_file_mb=0.00001)
    files = json.loads(re.search(r'<script id="embedded-data" type="application/json">(.*?)</script>',
                                 output.read_text(), re.S).group(1))['files']
    assert all(e.get('unavailable_reason') for e in files)


def test_primary_exports_keep_embedding_priority(tmp_path):
    (tmp_path / 'exports').mkdir()
    for name in ['coarse-facets.stl', 'fine-facets.stl', 'doesbot_enclosure_top.stl']:
        (tmp_path / 'exports' / name).write_bytes(name.encode() * 100)
    output = tmp_path / 'viewer' / 'index.html'
    build(tmp_path, output, max_total_mb=0.0032)
    files = json.loads(re.search(r'<script id="embedded-data" type="application/json">(.*?)</script>',
                                 output.read_text(), re.S).group(1))['files']
    assert next(e for e in files if e['path'].endswith('doesbot_enclosure_top.stl')).get('base64')
    assert next(e for e in files if e['path'].endswith('coarse-facets.stl')).get('unavailable_reason')


def test_portable_html_escapes_script_terminators_in_svg(tmp_path):
    (tmp_path / 'bad.svg').write_text('<svg><!-- </script> --></svg>')
    output = tmp_path / 'viewer' / 'index.html'
    build(tmp_path, output)
    files = json.loads(re.search(r'<script id="embedded-data" type="application/json">(.*?)</script>',
                                 output.read_text(), re.S).group(1))['files']
    assert base64.b64decode(files[0]['base64']).startswith(b'<svg>')


def test_portable_bundle_includes_navigation_image_and_dxf_runtime(tmp_path):
    from pathlib import Path
    root = Path(__file__).resolve().parents[1]
    enhancements = (root / 'viewer' / 'enhancements.js').read_text()
    template = (root / 'viewer' / 'index.html').read_text()
    assert '<script id="viewer-enhancements">\n' + enhancements + '\n</script>' in template
    assert 'viewer-nav viewer-prev' in enhancements
    assert 'viewer-nav viewer-next' in enhancements
    assert 'viewer-fullscreen-fallback' in enhancements
    assert 'ArrowRight' in enhancements
    assert 'dxfSvg(source)' in enhancements
    assert 'touch-action:none' in enhancements
    output = tmp_path / 'viewer' / 'index.html'
    build(tmp_path, output)
    assert enhancements in output.read_text()


def test_dxf_and_image_files_are_embedded_and_indexed(tmp_path):
    (tmp_path / 'drawing.dxf').write_text('0\nSECTION\n2\nENTITIES\n0\nLINE\n10\n0\n20\n0\n11\n4\n21\n3\n0\nENDSEC\n0\nEOF\n')
    for filename in ('example.png', 'example.bmp', 'example.avif'):
        (tmp_path / filename).write_bytes(b'mock image bytes')
    output = tmp_path / 'viewer' / 'index.html'
    build(tmp_path, output)
    files = json.loads(re.search(r'<script id="embedded-data" type="application/json">(.*?)</script>',
                                 output.read_text(), re.S).group(1))['files']
    assert {entry['path'] for entry in files} == {'drawing.dxf', 'example.png', 'example.bmp', 'example.avif'}
    assert all(entry.get('base64') or entry.get('ref') for entry in files)


def test_step_uses_available_mesh_proxy_without_modifying_source(tmp_path):
    (tmp_path / 'cad').mkdir()
    (tmp_path / 'exports').mkdir()
    (tmp_path / 'cad' / 'plate.step').write_text('ISO-10303-21;')
    (tmp_path / 'exports' / 'plate.stl').write_bytes(b'fake mesh')
    output = tmp_path / 'viewer' / 'index.html'
    build(tmp_path, output)
    files = json.loads(re.search(r'<script id="embedded-data" type="application/json">(.*?)</script>',
                                 output.read_text(), re.S).group(1))['files']
    step = next(entry for entry in files if entry['path'].endswith('plate.step'))
    assert step['proxy'] == 'exports/plate.stl'
    assert 'base64' not in step
    assert (tmp_path / 'cad' / 'plate.step').read_text() == 'ISO-10303-21;'
