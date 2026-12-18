<!-- cdaprod:branding:start -->
<p align="center">
  <img src="https://raw.githubusercontent.com/Cdaprod/Cdaprod/main/assets/branding/logo.svg#gh-light-mode-only" alt="Cdaprod/" width="80%">
  <img src="https://raw.githubusercontent.com/Cdaprod/Cdaprod/main/assets/branding/logo-dark.svg#gh-dark-mode-only" alt="Cdaprod/" width="80%">
</p>
<!-- cdaprod:branding:end -->

# cad-toolbox

Cross-application CAD/geometry toolbox for command-line, build123d, CadQuery,
FreeCAD, Blender, OpenSCAD and mesh workflows.

The repo is organized **operation first, application second**.

## What is implemented

### CLI
- `cad inspect`
- `cad bounds`
- `cad convert`
- `cad scale`
- `cad align`
- `cad repair`
- `cad boolean`
- `cad step-info`
- `cad backend`
- `cad make button-array`
- `cad make port-cutter`

### Backends
- `trimesh` for mesh inspection, repair, conversion, alignment and scaling
- `build123d` for STEP import/export and BREP booleans
- `CadQuery` adapter for STEP import/export and BREP booleans
- Blender adapter callable from Blender Python
- FreeCAD adapter callable from FreeCAD Python
- OpenSCAD runner adapter

### Reusable geometry
- units
- transforms
- bounds
- alignment
- scaling
- mesh repair / normals / manifold inspection
- BREP booleans
- button/port/fastener cutters
- reference envelopes and placement helpers

### Recipes
- Historical Doesbot CNC enclosure example in build123d — see the [authoritative Doesbot enclosure repository](https://github.com/Cdaprod/doesbot-cnc-enclosure) for the current FreeCAD master and validated mesh exports; older local toolbox exports are not the current mechanical authority.
- STEP → STL
- mesh → repaired mesh
- align model to origin
- create port cutter
- split enclosure starter

## Install

Recommended on macOS:

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -U pip
python -m pip install -e ".[all]"
```

If `cadquery` and `build123d` conflict in a specific environment, install the
core + one CAD backend first:

```bash
python -m pip install -e ".[mesh,build123d,dev]"
```

or:

```bash
python -m pip install -e ".[mesh,cadquery,dev]"
```

## Examples

```bash
cad inspect model.step
cad bounds model.stl
cad repair bad.stl repaired.stl
cad align model.stl aligned.stl --center-xy --bottom-z
cad scale inch-part.stl mm-part.stl --factor 25.4
cad convert part.stl part.obj
cad convert part.step part.stl --linear-deflection 0.15
cad boolean cut enclosure.step cutter.step enclosure-cut.step --engine build123d
cad make button-array buttons.step --count 3 --width 4 --depth 6 --height 2.5 --spacing 12
cad make port-cutter hdmi-cutter.step --width 15 --height 7 --depth 12 --clearance 0.35
```

## Repo rule

If functionality is reusable outside one application, it belongs under
`src/cadtoolbox/`.

If it must execute inside Blender or FreeCAD, use `scripts/<app>/`.

If it is a specific solved workflow, use `recipes/<workflow>/`.

## Working models vs tooling

Do not turn this repository into a dump of downloaded STEP/STL files. Keep
project models in your separate 3D-model repository. This repo should stay
small enough to clone quickly from your MacBook or iPhone.

## Portable model browser

[![Example CAD artifact — Doesbot V24 closed assembly](https://raw.githubusercontent.com/Cdaprod/doesbot-cnc-enclosure/a6c278b22cc581f428634866a715187d5d3450ba/previews/closed-assembly.png)](viewer/index.html)

*Example geometry from the authoritative Doesbot enclosure project; select the image to locate the portable HTML viewer.*

Copy `viewer/index.html` anywhere and open it in a browser that permits local
JavaScript and WebGL. Use **Open files** to select one or more files; the HTML
has no runtime network or server dependencies. Use the semi-transparent **‹ / ›**
buttons inside the viewport (or desktop left/right arrow keys) to browse
filtered artifacts without scrolling back to the dropdown. The counter shows
the current file position. Use the fullscreen control to focus on the artifact;
iOS browsers without the Fullscreen API use a fixed-position viewport fallback.
For images, pinch to zoom, drag to pan after zooming, double-tap/click to zoom,
and swipe left/right to change files when not zoomed. For 3D models, drag to
orbit, pinch to zoom, and Reset view to fit the model. GPU drawing pauses while
viewing images or when the tab is hidden. STL, OBJ, PLY, 3MF and self-contained GLB
render in 3D; PNG/JPEG/WebP/GIF/SVG/BMP/AVIF images display directly.
Simple ASCII DXF files render as actual scalable SVG geometry (LINE, CIRCLE,
ARC, LWPOLYLINE, POINT); entities such as blocks, dimensions, hatches and
splines need a dedicated converter and are reported as unsupported or approximated. FreeCAD files show their embedded
thumbnail when present. STEP/IGES are indexed and display an existing same-stem exported STL/3MF/GLB
mesh proxy where one is available (in the model directory or `exports/`).
This is a tessellated *preview*, not an editable B-rep or in-browser STEP
importer. Without a matching proxy, the viewer reports that conversion is
needed. OpenSCAD and G-code still require a preview export. External glTF resources are not
loaded; export a self-contained GLB instead.

To make a repository-specific copy with a recursive index and embedded files:

```sh
cad viewer build /path/to/repository
# Default output: /path/to/repository/viewer/index.html
cad viewer build /path/to/repository --output /path/to/browser.html --max-file-mb 10 --max-total-mb 50
```

The defaults consider source files up to 32 MiB and store at most 30 MiB of embedded payloads (before base64 encoding). Repetitive meshes use lossless DEFLATE compression and identical file bytes are deduplicated; the browser restores the exact original bytes through native `DecompressionStream` (Safari 16.4+). STL exports for the main assembly are prioritized ahead of example presets. Files excluded by limits remain indexed with a specific reason; **Open files** loads their originals. FreeCAD thumbnails are embedded instead of full native documents. When compressed data is unsupported by an older browser, open the original file manually. The generated HTML remains fully portable when copied out of the repository. The generated file
is standalone and carries its previews when copied elsewhere. Browsers cannot
silently enumerate adjacent folders; select files manually or regenerate the
index when repository contents change. Large files may exceed mobile memory.
Working Copy/iOS behavior must be tested on the actual device.

The viewer bundles Three.js 0.180.0 and its example loaders under the MIT
license. To rebuild the bundled application after editing `viewer/app.js`,
install `three@0.180.0` and `esbuild@0.25.10` in a temporary build directory,
bundle `app.js` as a minified IIFE, and replace the final inline script in the
HTML. No build tools are needed to use the HTML.
