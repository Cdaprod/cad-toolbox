/* Portable viewer enhancements. Bundled inline by cad-toolbox; no runtime imports. */
(() => {
  'use strict';
  const $ = (selector) => document.querySelector(selector);
  const stage = $('#stage');
  const picture = $('#picture');
  const models = $('#models');
  const details = $('#details');
  const message = $('#message');
  const filesInput = $('#files');
  if (!stage || !picture || !models) return;
  const manifest = JSON.parse($('#embedded-data').textContent);
  const indexed = new Map((manifest.files || []).map((entry) => [entry.path, entry]));
  const selectedFiles = new Map();
  let activeDxf = null;
  let activeLoad = 0;
  let scale = 1, translateX = 0, translateY = 0;
  const pointers = new Map();
  let lastPinch = 0, pointerStart = null, didDrag = false;
  const styles = document.createElement('style');
  styles.textContent = [
    '#stage{isolation:isolate}',
    '#stage #picture{width:100%;height:100%;max-width:none;max-height:none;object-fit:contain;touch-action:none;user-select:none;-webkit-user-drag:none;will-change:transform}',
    '#stage .viewer-nav{position:absolute;z-index:10;top:50%;transform:translateY(-50%);width:36px;height:54px;border:0;border-radius:8px;background:rgba(11,26,36,.58);color:white;opacity:.65;display:grid;place-items:center;padding:0;touch-action:manipulation;backdrop-filter:blur(5px)}',
    '#stage .viewer-nav:hover,#stage .viewer-nav:focus-visible{opacity:1;background:rgba(11,26,36,.9)}',
    '#stage .viewer-nav:disabled{opacity:.15;pointer-events:none}',
    '#stage .viewer-prev{left:5px}#stage .viewer-next{right:5px}',
    '#stage .viewer-toolbar{position:absolute;top:8px;right:8px;z-index:11;display:flex;align-items:center;gap:8px;pointer-events:none}',
    '#stage .viewer-toolbar button{pointer-events:auto;min-width:32px;min-height:32px;color:white;border:1px solid rgba(255,255,255,.22);background:rgba(11,26,36,.55);border-radius:8px;font-size:17px;padding:2px}',
    '#stage .viewer-counter{font:12px system-ui,sans-serif;color:#dceaf0;background:rgba(11,26,36,.6);padding:6px 9px;border-radius:7px}',
    '#stage .viewer-dxf{position:absolute;inset:0;width:100%;height:100%;z-index:1;touch-action:pan-x pan-y}',
    '#stage.viewer-fullscreen-fallback{position:fixed!important;inset:0!important;z-index:2147483640!important;width:100vw!important;height:100dvh!important;max-height:none!important;border-radius:0!important;margin:0!important}',
    'body.viewer-locked{overflow:hidden!important}',
    '@media (max-width:450px){#stage .viewer-nav{width:29px;height:49px;opacity:.55}#stage .viewer-toolbar{top:5px;right:5px}}',
    '@media (prefers-reduced-motion:reduce){#stage .viewer-nav{transition:none}}'
  ].join('');
  document.head.append(styles);
  const mk = (tag, classes, label, title) => {
    const element = document.createElement(tag);
    element.className = classes;
    element.textContent = label;
    if (title) {
      element.setAttribute('aria-label', title);
      element.title = title;
    }
    return element;
  };
  const prev = mk('button', 'viewer-nav viewer-prev', '\u2039', 'Previous artifact');
  const next = mk('button', 'viewer-nav viewer-next', '\u203a', 'Next artifact');
  prev.type = next.type = 'button';
  const toolbar = mk('div', 'viewer-toolbar', '');
  const counter = mk('span', 'viewer-counter', '0 / 0');
  counter.setAttribute('aria-live', 'polite');
  const full = mk('button', 'viewer-expand', '\u2922', 'Toggle fullscreen');
  full.type = 'button';
  toolbar.append(counter, full);
  stage.append(prev, next, toolbar);

  const choices = () => [...models.options].filter((option) => !!option.value);
  const synchronize = () => {
    const list = choices();
    const position = list.findIndex((option) => option.value === models.value);
    const valid = position >= 0;
    counter.textContent = valid ? String(position + 1) + ' / ' + list.length : '0 / ' + list.length;
    prev.disabled = !valid || list.length < 2;
    next.disabled = !valid || list.length < 2;
  };
  const go = (direction) => {
    const list = choices();
    const index = list.findIndex((option) => option.value === models.value);
    if (index < 0 || list.length < 2) return;
    const target = list[(index + direction + list.length) % list.length];
    models.value = target.value;
    models.dispatchEvent(new Event('change', {bubbles: true}));
  };
  prev.addEventListener('click', () => go(-1));
  next.addEventListener('click', () => go(1));
  const observer = new MutationObserver(synchronize);
  observer.observe(models, {childList: true});
  models.addEventListener('change', () => { resetImage(); synchronize(); handleSelected(); });
  document.addEventListener('keydown', (event) => {
    const tag = document.activeElement && document.activeElement.tagName;
    if (event.altKey || event.ctrlKey || event.metaKey || ['INPUT','SELECT','TEXTAREA'].includes(tag)) return;
    if (event.key === 'ArrowLeft' || event.key === 'ArrowRight') {
      event.preventDefault();
      go(event.key === 'ArrowLeft' ? -1 : 1);
    }
    if (event.key === 'Escape') exitFallback();
  });
  const exitFallback = () => {
    stage.classList.remove('viewer-fullscreen-fallback');
    document.body.classList.remove('viewer-locked');
    full.textContent = '\u2922';
  };
  full.addEventListener('click', async () => {
    if (document.fullscreenElement === stage) {
      await document.exitFullscreen();
      return;
    }
    if (stage.classList.contains('viewer-fullscreen-fallback')) {
      exitFallback();
      return;
    }
    try {
      if (typeof stage.requestFullscreen === 'function') {
        await stage.requestFullscreen();
        return;
      }
    } catch (_) { /* iOS WebKit can deny element fullscreen. */ }
    stage.classList.add('viewer-fullscreen-fallback');
    document.body.classList.add('viewer-locked');
    full.textContent = '\u2715';
  });
  document.addEventListener('fullscreenchange', () => {
    full.textContent = document.fullscreenElement === stage ? '\u2715' : '\u2922';
  });

  function imageVisible() { return !picture.hidden && !!picture.getAttribute('src'); }
  function applyImage() {
    picture.style.transform = 'translate(' + translateX + 'px,' + translateY + 'px) scale(' + scale + ')';
    picture.style.cursor = scale > 1 ? 'grab' : 'zoom-in';
  }
  function resetImage() {
    pointers.clear();
    scale = 1;
    translateX = translateY = 0;
    lastPinch = 0;
    pointerStart = null;
    applyImage();
  }
  picture.addEventListener('load', resetImage);
  picture.addEventListener('dblclick', (event) => {
    event.preventDefault();
    scale = scale > 1 ? 1 : 2.2;
    if (scale === 1) translateX = translateY = 0;
    applyImage();
  });
  picture.addEventListener('wheel', (event) => {
    if (!imageVisible()) return;
    event.preventDefault();
    scale = Math.max(1, Math.min(8, scale * (event.deltaY > 0 ? .9 : 1.1)));
    if (scale === 1) translateX = translateY = 0;
    applyImage();
  }, {passive: false});
  picture.addEventListener('pointerdown', (event) => {
    if (!imageVisible()) return;
    picture.setPointerCapture(event.pointerId);
    pointers.set(event.pointerId, {x: event.clientX, y: event.clientY});
    if (pointers.size === 1) {
      pointerStart = {x: event.clientX, y: event.clientY};
      didDrag = false;
    } else {
      pointerStart = null;
      const two = [...pointers.values()];
      lastPinch = Math.hypot(two[0].x - two[1].x, two[0].y - two[1].y);
    }
  });
  picture.addEventListener('pointermove', (event) => {
    const previous = pointers.get(event.pointerId);
    if (!previous) return;
    pointers.set(event.pointerId, {x: event.clientX, y: event.clientY});
    if (pointers.size === 2) {
      const two = [...pointers.values()];
      const distance = Math.hypot(two[0].x - two[1].x, two[0].y - two[1].y);
      if (lastPinch) scale = Math.max(1, Math.min(8, scale * distance / lastPinch));
      lastPinch = distance;
      if (scale === 1) translateX = translateY = 0;
      didDrag = true;
      applyImage();
    } else if (scale > 1) {
      translateX += event.clientX - previous.x;
      translateY += event.clientY - previous.y;
      didDrag = true;
      applyImage();
    }
  });
  const releasePointer = (event) => {
    if (!pointers.has(event.pointerId)) return;
    pointers.delete(event.pointerId);
    if (pointerStart && pointers.size === 0 && scale <= 1.02 && !didDrag) {
      const dx = event.clientX - pointerStart.x, dy = event.clientY - pointerStart.y;
      if (Math.abs(dx) > 65 && Math.abs(dx) > Math.abs(dy) * 1.5) go(dx < 0 ? 1 : -1);
    }
    if (pointers.size < 2) lastPinch = 0;
    pointerStart = null;
  };
  picture.addEventListener('pointerup', releasePointer);
  picture.addEventListener('pointercancel', releasePointer);
  $('#fit').addEventListener('click', () => {
    if (imageVisible()) resetImage();
  });
  // Capture file objects before the legacy onChange callback clears its file input.
  filesInput.addEventListener('change', (event) => {
    for (const file of event.target.files) selectedFiles.set(file.webkitRelativePath || file.name, file);
  }, true);
  filesInput.addEventListener('change', () => queueMicrotask(() => { synchronize(); handleSelected(); }));

  const textDecoder = new TextDecoder();
  async function embeddedBytes(entry) {
    if (selectedFiles.has(entry.path)) return selectedFiles.get(entry.path).arrayBuffer();
    if (entry.ref) {
      const target = indexed.get(entry.ref);
      if (!target) throw Error('Missing embedded DXF reference ' + entry.ref);
      return embeddedBytes(target);
    }
    if (!entry.base64) throw Error(entry.unavailable_reason || 'Open the source file to inspect the DXF.');
    const decoded = atob(entry.base64);
    const bytes = new Uint8Array(decoded.length);
    for (let i = 0; i < decoded.length; i++) bytes[i] = decoded.charCodeAt(i);
    if (entry.compression === 'deflate') {
      if (!('DecompressionStream' in window)) throw Error('Embedded compression is not supported on this browser.');
      return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('deflate'))).arrayBuffer();
    }
    return bytes.buffer;
  }
  function dxfSvg(source) {
    // Lightweight offline ASCII DXF reader for the common geometric ENTITIES.
    // Deliberately reports unsupported elements rather than silently inventing geometry.
    const lines = source.replace(/\r/g, '').split('\n');
    const pairs = [];
    for (let i = 0; i + 1 < lines.length; i += 2) pairs.push([Number(lines[i].trim()), lines[i + 1].trim()]);
    let section = '', i = 0, found = 0, unsupported = 0;
    const elements = [];
    const bounds = [Infinity, Infinity, -Infinity, -Infinity];
    const addPoint = (x, y) => {
      if (!Number.isFinite(x) || !Number.isFinite(y)) return;
      bounds[0] = Math.min(bounds[0], x); bounds[1] = Math.min(bounds[1], y);
      bounds[2] = Math.max(bounds[2], x); bounds[3] = Math.max(bounds[3], y);
    };
    const numeric = (fields, code, fallback = 0) => {
      const item = fields.find((field) => field[0] === code);
      return item ? Number(item[1]) : fallback;
    };
    const esc = (num) => String(Number(num).toFixed(5));
    while (i < pairs.length) {
      const [code, value] = pairs[i++];
      if (code !== 0) continue;
      if (value === 'SECTION') {
        section = pairs[i] && pairs[i][0] === 2 ? pairs[i++][1] : '';
        continue;
      }
      if (value === 'ENDSEC') { section = ''; continue; }
      if (section !== 'ENTITIES' || ['ENDTAB','EOF'].includes(value)) continue;
      const fields = [];
      while (i < pairs.length && pairs[i][0] !== 0) fields.push(pairs[i++]);
      const a = numeric(fields, 10), b = numeric(fields, 20);
      if (value === 'LINE') {
        const x = numeric(fields, 11), y = numeric(fields, 21);
        addPoint(a,b); addPoint(x,y);
        elements.push(['line', {x1:a,y1:b,x2:x,y2:y}]); found++;
      } else if (value === 'CIRCLE' || value === 'ARC') {
        const r = numeric(fields, 40);
        if (!(r > 0)) { unsupported++; continue; }
        addPoint(a-r,b-r); addPoint(a+r,b+r);
        if (value === 'CIRCLE') elements.push(['circle',{cx:a,cy:b,r}]);
        else {
          const start = numeric(fields,50)*Math.PI/180, end = numeric(fields,51)*Math.PI/180;
          const delta = (numeric(fields,51)-numeric(fields,50)+360)%360;
          const x1=a+r*Math.cos(start), y1=b+r*Math.sin(start), x2=a+r*Math.cos(end), y2=b+r*Math.sin(end);
          elements.push(['path',{d:'M'+esc(x1)+' '+esc(y1)+' A'+esc(r)+' '+esc(r)+' 0 '+(delta>180?1:0)+' 1 '+esc(x2)+' '+esc(y2)}]);
        }
        found++;
      } else if (value === 'LWPOLYLINE') {
        const vertices = [];
        let x = null;
        for (const [key,val] of fields) {
          if (key===10) x=Number(val);
          if (key===20 && x!==null) { vertices.push([x,Number(val)]); x=null; }
        }
        if (!vertices.length) { unsupported++; continue; }
        vertices.forEach((xy)=>addPoint(xy[0],xy[1]));
        const closed = (numeric(fields,70)&1)!==0;
        const d='M'+vertices.map((p)=>esc(p[0])+' '+esc(p[1])).join(' L')+(closed?' Z':'');
        elements.push(['path',{d}]); found++;
        if (fields.some((field)=>field[0]===42 && Number(field[1])!==0)) unsupported++; // bulges are approximated by chords
      } else if (value === 'POINT') {
        addPoint(a,b);
        elements.push(['circle',{cx:a,cy:b,r:.5}]); found++;
      } else {
        unsupported++;
      }
    }
    if (!found) throw Error('No supported ASCII DXF geometry found. Supported: LINE, CIRCLE, ARC, LWPOLYLINE, POINT. Export an SVG/mesh for complex DXFs.');
    const ns='http://www.w3.org/2000/svg';
    const svg=document.createElementNS(ns,'svg');
    svg.classList.add('viewer-dxf');
    svg.setAttribute('role','img');
    svg.setAttribute('aria-label','DXF geometry preview');
    const w=Math.max(bounds[2]-bounds[0],1), h=Math.max(bounds[3]-bounds[1],1);
    const pad=Math.max(w,h)*.06;
    svg.setAttribute('viewBox',[bounds[0]-pad,-bounds[3]-pad,w+pad*2,h+pad*2].join(' '));
    svg.setAttribute('preserveAspectRatio','xMidYMid meet');
    const group=document.createElementNS(ns,'g');
    group.setAttribute('transform','scale(1,-1)');
    group.setAttribute('fill','none');
    group.setAttribute('stroke','#b7e1fa');
    group.setAttribute('stroke-linecap','round');
    group.setAttribute('stroke-linejoin','round');
    group.setAttribute('stroke-width',String(Math.max(w,h)/550));
    for (const [tag,attrs] of elements) {
      const element=document.createElementNS(ns,tag);
      for (const [key,val] of Object.entries(attrs)) element.setAttribute(key,String(val));
      group.append(element);
    }
    svg.append(group);
    return {svg, found, unsupported};
  }
  async function handleSelected() {
    const run=++activeLoad;
    if (activeDxf) { activeDxf.remove(); activeDxf=null; }
    const path=models.value;
    if (!/\.dxf$/i.test(path)) return;
    const entry=indexed.get(path) || {path};
    try {
      let contents = selectedFiles.has(path) ? await selectedFiles.get(path).arrayBuffer() : await embeddedBytes(entry);
      if (run !== activeLoad || models.value !== path) return;
      const parsed=dxfSvg(textDecoder.decode(contents));
      activeDxf=parsed.svg;
      stage.append(activeDxf);
      message.hidden=true;
      picture.hidden=true;
      details.textContent=String(parsed.found)+' DXF entities rendered' + (parsed.unsupported ? '; '+parsed.unsupported+' unsupported or approximated' : '');
    } catch (error) {
      if (run !== activeLoad) return;
      details.textContent='DXF preview unavailable';
      message.textContent=error.message||String(error);
      message.hidden=false;
    }
  }
  const initial=()=>{synchronize(); handleSelected();};
  queueMicrotask(initial);
})();