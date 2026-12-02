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
