/* Wallpaper Studio — a fully client-side wallpaper composer.
   Images stay on your machine; everything is drawn with the Canvas 2D API. */
(() => {
  'use strict';

  const $ = (sel, root = document) => root.querySelector(sel);
  const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
  const clamp = (n, a, b) => Math.min(b, Math.max(a, n));

  const PRESETS = [
    ['1920 × 1080  ·  Full HD', 1920, 1080],
    ['2560 × 1440  ·  QHD', 2560, 1440],
    ['3840 × 2160  ·  4K UHD', 3840, 2160],
    ['1366 × 768   ·  Laptop', 1366, 768],
    ['1440 × 900   ·  MacBook', 1440, 900],
    ['3440 × 1440  ·  Ultrawide', 3440, 1440],
    ['1080 × 1920  ·  Portrait', 1080, 1920],
  ];

  const FILTER_DEFAULTS = {
    brightness: 100, contrast: 100, saturate: 100,
    blur: 0, hue: 0, grayscale: 0, sepia: 0,
  };

  const state = {
    width: 1920,
    height: 1080,
    bg: { mode: 'color', c1: '#0b1020', c2: '#3b1d6e', angle: 135 },
    layers: [],
    selectedId: null,
    zoomFactor: 1,
  };

  let idSeq = 1;
  const canvas = $('#canvas');
  const ctx = canvas.getContext('2d');
  const selected = () => state.layers.find(l => l.id === state.selectedId) || null;

  /* ── Toast ─────────────────────────────────────────────── */
  let toastTimer;
  function toast(message) {
    const el = $('#toast');
    el.textContent = message;
    el.classList.add('show');
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => el.classList.remove('show'), 2600);
  }

  /* ── Drawing ───────────────────────────────────────────── */
  function filterString(f) {
    return [
      `brightness(${f.brightness}%)`, `contrast(${f.contrast}%)`,
      `saturate(${f.saturate}%)`, `blur(${f.blur}px)`,
      `hue-rotate(${f.hue}deg)`, `grayscale(${f.grayscale}%)`,
      `sepia(${f.sepia}%)`,
    ].join(' ');
  }

  function drawBackground(c, w, h, bg) {
    if (bg.mode === 'gradient') {
      const rad = bg.angle * Math.PI / 180;
      const len = (w + h) / 2;
      const cx = w / 2, cy = h / 2;
      const dx = Math.cos(rad) * len, dy = Math.sin(rad) * len;
      const grad = c.createLinearGradient(cx - dx, cy - dy, cx + dx, cy + dy);
      grad.addColorStop(0, bg.c1);
      grad.addColorStop(1, bg.c2);
      c.fillStyle = grad;
    } else {
      c.fillStyle = bg.c1;
    }
    c.fillRect(0, 0, w, h);
  }

  function drawScene(c, layers, w, h, bg) {
    drawBackground(c, w, h, bg);
    for (const l of layers) {
      if (!l.visible) continue;
      c.save();
      c.globalAlpha = l.opacity;
      c.globalCompositeOperation = l.blend;
      c.filter = filterString(l.filters);
      c.translate(l.cx, l.cy);
      c.rotate(l.rot);
      c.drawImage(l.img, -l.w / 2, -l.h / 2, l.w, l.h);
      c.restore();
    }
    c.filter = 'none';
    c.globalAlpha = 1;
    c.globalCompositeOperation = 'source-over';
  }

  function canvasScale() {
    const rect = canvas.getBoundingClientRect();
    return rect.width ? canvas.width / rect.width : 1;
  }

  function localToWorld(l, lx, ly) {
    const c = Math.cos(l.rot), s = Math.sin(l.rot);
    return { x: l.cx + lx * c - ly * s, y: l.cy + lx * s + ly * c };
  }
  function worldToLocal(l, px, py) {
    const dx = px - l.cx, dy = py - l.cy;
    const c = Math.cos(l.rot), s = Math.sin(l.rot);
    return { x: dx * c + dy * s, y: -dx * s + dy * c };
  }

  const CORNERS = [[-1, -1], [1, -1], [1, 1], [-1, 1]];

  function rotateHandlePos(l, z) {
    return localToWorld(l, 0, -l.h / 2 - 28 * z);
  }

  function drawSelection(c, l, z) {
    c.save();
    c.lineWidth = 1.5 * z;
    c.strokeStyle = '#8b6cff';
    c.fillStyle = '#ffffff';

    // bounding box
    c.setLineDash([6 * z, 4 * z]);
    c.beginPath();
    CORNERS.forEach(([sx, sy], i) => {
      const p = localToWorld(l, sx * l.w / 2, sy * l.h / 2);
      i ? c.lineTo(p.x, p.y) : c.moveTo(p.x, p.y);
    });
    c.closePath();
    c.stroke();
    c.setLineDash([]);

    // corner handles
    const hs = 6 * z;
    for (const [sx, sy] of CORNERS) {
      const p = localToWorld(l, sx * l.w / 2, sy * l.h / 2);
      c.fillRect(p.x - hs, p.y - hs, hs * 2, hs * 2);
      c.strokeRect(p.x - hs, p.y - hs, hs * 2, hs * 2);
    }

    // rotation handle
    const top = localToWorld(l, 0, -l.h / 2);
    const handle = rotateHandlePos(l, z);
    c.beginPath();
    c.moveTo(top.x, top.y);
    c.lineTo(handle.x, handle.y);
    c.stroke();
    c.beginPath();
    c.arc(handle.x, handle.y, 6 * z, 0, Math.PI * 2);
    c.fill();
    c.stroke();
    c.restore();
  }

  function renderCanvas() {
    drawScene(ctx, state.layers, state.width, state.height, state.bg);
    const l = selected();
    if (l) drawSelection(ctx, l, canvasScale());
    updateStatus();
  }

  /* ── Layer helpers ─────────────────────────────────────── */
  function makeLayer(img, name, index) {
    const s = Math.min(
      (state.width * 0.62) / img.width,
      (state.height * 0.62) / img.height,
      2
    );
    const w = img.width * s, h = img.height * s;
    return {
      id: idSeq++, name, img, src: img.src,
      cx: state.width / 2 + (index % 5) * 24 - 48,
      cy: state.height / 2 + (index % 5) * 24 - 48,
      w, h, rot: 0, opacity: 1, blend: 'source-over',
      visible: true, locked: false,
      filters: { ...FILTER_DEFAULTS },
    };
  }

  function select(id) {
    if (state.selectedId === id) return;
    state.selectedId = id;
    renderLayerList();
    syncInspector();
    renderCanvas();
  }

  function addImages(files) {
    const images = [...files].filter(f => f.type.startsWith('image/'));
    if (!images.length) { toast('No image files found'); return; }
    let remaining = images.length;
    let added = 0;

    images.forEach((file, index) => {
      const reader = new FileReader();
      reader.onload = () => {
        const img = new Image();
        img.onload = () => {
          const layer = makeLayer(img, file.name || `Image ${index + 1}`, index);
          if ($('#autoFitNew').checked) fitLayerToCanvas(layer, 'fit');
          state.layers.push(layer);
          added++;
          if (--remaining === 0) {
            state.selectedId = state.layers[state.layers.length - 1].id;
            commit();
            renderAll();
            toast(`Added ${added} image${added === 1 ? '' : 's'}`);
          }
        };
        img.onerror = () => {
          if (--remaining === 0) { commit(); renderAll(); }
          toast(`Could not read ${file.name}`);
        };
        img.src = reader.result;
      };
      reader.onerror = () => {
        if (--remaining === 0) { commit(); renderAll(); }
        toast(`Could not read ${file.name}`);
      };
      reader.readAsDataURL(file);
    });
  }

  function deleteLayer(id) {
    state.layers = state.layers.filter(l => l.id !== id);
    if (state.selectedId === id) state.selectedId = null;
    commit();
    renderAll();
    toast('Layer removed');
  }

  function duplicateLayer() {
    const l = selected();
    if (!l) return;
    const copy = {
      ...l, id: idSeq++, name: `${l.name} copy`,
      cx: l.cx + 32, cy: l.cy + 32,
      filters: { ...l.filters },
    };
    state.layers.push(copy);
    state.selectedId = copy.id;
    commit();
    renderAll();
  }

  function setAsBackground() {
    const l = selected();
    if (!l) return;
    const s = Math.max(state.width / l.img.width, state.height / l.img.height);
    l.w = l.img.width * s;
    l.h = l.img.height * s;
    l.cx = state.width / 2;
    l.cy = state.height / 2;
    l.rot = 0;
    state.layers = state.layers.filter(x => x.id !== l.id);
    state.layers.unshift(l);
    commit();
    renderAll();
    toast('Image set as background layer');
  }

  function fitLayerToCanvas(l, mode) {
    // 'fit' = largest size that stays entirely inside the canvas;
    // 'fill' = cover the whole canvas, cropping any overflow.
    const s = mode === 'fill'
      ? Math.max(state.width / l.img.width, state.height / l.img.height)
      : Math.min(state.width / l.img.width, state.height / l.img.height);
    l.w = l.img.width * s;
    l.h = l.img.height * s;
    l.cx = state.width / 2;
    l.cy = state.height / 2;
    l.rot = 0;
  }

  function fitSelected(mode) {
    const l = selected();
    if (!l) { toast('Select an image first'); return; }
    fitLayerToCanvas(l, mode);
    commit();
    syncInspector();
    renderCanvas();
    toast(mode === 'fill' ? 'Image fills the canvas' : 'Image auto-fit to canvas');
  }

  function centerSelected() {
    const l = selected();
    if (!l) return;
    l.cx = state.width / 2;
    l.cy = state.height / 2;
    commit();
    syncInspector();
    renderCanvas();
  }

  function tileLayers() {
    const items = state.layers.filter(l => l.visible && !l.locked);
    if (items.length < 2) { toast('Add at least two unlocked images to tile'); return; }
    const cols = Math.ceil(Math.sqrt(items.length));
    const rows = Math.ceil(items.length / cols);
    const pad = Math.min(state.width, state.height) * 0.012;
    const cellW = (state.width - pad * (cols + 1)) / cols;
    const cellH = (state.height - pad * (rows + 1)) / rows;
    items.forEach((l, i) => {
      const col = i % cols, row = Math.floor(i / cols);
      const s = Math.min(cellW / l.img.width, cellH / l.img.height);
      l.w = l.img.width * s;
      l.h = l.img.height * s;
      l.cx = pad + cellW / 2 + col * (cellW + pad);
      l.cy = pad + cellH / 2 + row * (cellH + pad);
      l.rot = 0;
    });
    commit();
    syncInspector();
    renderCanvas();
    toast(`Tiled ${items.length} images`);
  }

  /* ── Layer list UI ─────────────────────────────────────── */
  function renderLayerList() {
    const list = $('#layerList');
    list.innerHTML = '';
    $('#layerCount').textContent = state.layers.length;

    if (!state.layers.length) {
      const empty = document.createElement('div');
      empty.className = 'list-empty';
      empty.textContent = 'No images yet. Add some to start.';
      list.appendChild(empty);
      return;
    }

    // show topmost layers first
    [...state.layers].reverse().forEach(l => {
      const item = document.createElement('div');
      item.className = 'layer-item' + (l.id === state.selectedId ? ' selected' : '');

      const thumb = document.createElement('div');
      thumb.className = 'layer-thumb';
      thumb.style.backgroundImage = `url("${l.src}")`;

      const name = document.createElement('div');
      name.className = 'layer-name';
      name.textContent = l.name;

      const tools = document.createElement('div');
      tools.className = 'layer-tools';

      const eye = document.createElement('button');
      eye.className = 'mini-btn' + (l.visible ? ' active' : '');
      eye.title = l.visible ? 'Hide layer' : 'Show layer';
      eye.textContent = l.visible ? '◉' : '○';
      eye.addEventListener('click', e => {
        e.stopPropagation();
        l.visible = !l.visible; commit(); renderLayerList(); renderCanvas();
      });

      const lock = document.createElement('button');
      lock.className = 'mini-btn' + (l.locked ? ' active' : '');
      lock.title = l.locked ? 'Unlock layer' : 'Lock layer';
      lock.textContent = l.locked ? '🔒' : '🔓';
      lock.addEventListener('click', e => {
        e.stopPropagation();
        l.locked = !l.locked; commit(); renderLayerList(); renderCanvas();
      });

      const del = document.createElement('button');
      del.className = 'mini-btn';
      del.title = 'Delete layer';
      del.textContent = '×';
      del.addEventListener('click', e => {
        e.stopPropagation(); deleteLayer(l.id);
      });

      tools.append(eye, lock, del);
      item.append(thumb, name, tools);
      item.addEventListener('click', () => select(l.id));
      list.appendChild(item);
    });
  }

  /* ── Inspector ─────────────────────────────────────────── */
  function syncInspector() {
    const l = selected();
    $('#inspectorEmpty').hidden = !!l;
    $('#inspector').hidden = !l;
    if (!l) return;

    $('#selName').textContent = l.name;
    $('#inX').value = Math.round(l.cx - l.w / 2);
    $('#inY').value = Math.round(l.cy - l.h / 2);
    $('#inW').value = Math.round(l.w);
    $('#inH').value = Math.round(l.h);

    const rot = Math.round(l.rot * 180 / Math.PI);
    $('#inRot').value = rot; $('#inRotOut').textContent = `${rot}°`;
    const op = Math.round(l.opacity * 100);
    $('#inOp').value = op; $('#inOpOut').textContent = `${op}%`;

    const ranges = [
      ['fBrightness', 'fBrightnessOut', 'brightness', v => `${v}%`],
      ['fContrast', 'fContrastOut', 'contrast', v => `${v}%`],
      ['fSaturate', 'fSaturateOut', 'saturate', v => `${v}%`],
      ['fBlur', 'fBlurOut', 'blur', v => `${v}px`],
      ['fHue', 'fHueOut', 'hue', v => `${v}°`],
      ['fGrayscale', 'fGrayscaleOut', 'grayscale', v => `${v}%`],
      ['fSepia', 'fSepiaOut', 'sepia', v => `${v}%`],
    ];
    for (const [id, outId, key, fmt] of ranges) {
      const v = l.filters[key];
      $(`#${id}`).value = v;
      $(`#${outId}`).textContent = fmt(v);
    }
    $('#inBlend').value = l.blend;
  }

  function bindInspector() {
    const transform = [
      ['inX', l => l.cx = +$('#inX').value + l.w / 2],
      ['inY', l => l.cy = +$('#inY').value + l.h / 2],
      ['inW', l => l.w = Math.max(8, +$('#inW').value)],
      ['inH', l => l.h = Math.max(8, +$('#inH').value)],
    ];
    for (const [id, apply] of transform) {
      const el = $(`#${id}`);
      el.addEventListener('input', () => {
        const l = selected(); if (!l || l.locked) return;
        apply(l); renderCanvas();
      });
      el.addEventListener('change', () => {
        const l = selected(); if (!l) return;
        commit(); syncInspector();
      });
    }

    function bindRange(id, outId, apply, fmt) {
      const el = $(`#${id}`), out = $(`#${outId}`);
      el.addEventListener('input', () => {
        const l = selected(); if (!l) return;
        const v = +el.value;
        apply(l, v);
        out.textContent = fmt(v);
        renderCanvas();
      });
      el.addEventListener('change', () => commit());
    }

    bindRange('inRot', 'inRotOut', (l, v) => l.rot = v * Math.PI / 180, v => `${v}°`);
    bindRange('inOp', 'inOpOut', (l, v) => l.opacity = v / 100, v => `${v}%`);
    bindRange('fBrightness', 'fBrightnessOut', (l, v) => l.filters.brightness = v, v => `${v}%`);
    bindRange('fContrast', 'fContrastOut', (l, v) => l.filters.contrast = v, v => `${v}%`);
    bindRange('fSaturate', 'fSaturateOut', (l, v) => l.filters.saturate = v, v => `${v}%`);
    bindRange('fBlur', 'fBlurOut', (l, v) => l.filters.blur = v, v => `${v}px`);
    bindRange('fHue', 'fHueOut', (l, v) => l.filters.hue = v, v => `${v}°`);
    bindRange('fGrayscale', 'fGrayscaleOut', (l, v) => l.filters.grayscale = v, v => `${v}%`);
    bindRange('fSepia', 'fSepiaOut', (l, v) => l.filters.sepia = v, v => `${v}%`);

    $('#inBlend').addEventListener('change', e => {
      const l = selected(); if (!l) return;
      l.blend = e.target.value; commit();
    });

    $('#actFit').addEventListener('click', () => fitSelected('fit'));
    $('#actFill').addEventListener('click', () => fitSelected('fill'));
    $('#actCenter').addEventListener('click', centerSelected);
    $('#actBack').addEventListener('click', setAsBackground);
    $('#actDup').addEventListener('click', duplicateLayer);
    $('#actDel').addEventListener('click', () => {
      const l = selected(); if (l) deleteLayer(l.id);
    });
  }

  /* ── Pointer interaction ───────────────────────────────── */
  let drag = null;

  function pointerPos(e) {
    const rect = canvas.getBoundingClientRect();
    return {
      x: (e.clientX - rect.left) * canvas.width / rect.width,
      y: (e.clientY - rect.top) * canvas.height / rect.height,
    };
  }

  function hitLayer(l, p) {
    const q = worldToLocal(l, p.x, p.y);
    return Math.abs(q.x) <= l.w / 2 && Math.abs(q.y) <= l.h / 2;
  }

  function capturePointer(e) {
    try { canvas.setPointerCapture(e.pointerId); } catch { /* harmless in some browsers */ }
  }

  canvas.addEventListener('pointerdown', e => {
    const p = pointerPos(e);
    const z = canvasScale();
    const l = selected();

    if (l) {
      // rotation handle
      const rh = rotateHandlePos(l, z);
      if (Math.hypot(p.x - rh.x, p.y - rh.y) <= 11 * z) {
        drag = { type: 'rotate', layer: l };
        capturePointer(e);
        e.preventDefault();
        return;
      }
      // corner resize handles
      for (const [sx, sy] of CORNERS) {
        const h = localToWorld(l, sx * l.w / 2, sy * l.h / 2);
        if (Math.hypot(p.x - h.x, p.y - h.y) <= 11 * z) {
          drag = {
            type: 'resize', layer: l, sx, sy,
            // Anchor must stay at the same point on screen for the whole drag.
            // Store it in world coords; a local-space point drifts as the
            // layer's center and size change during each pointermove.
            oppWorld: localToWorld(l, -sx * l.w / 2, -sy * l.h / 2),
            aspect: l.w / l.h,
          };
          capturePointer(e);
          e.preventDefault();
          return;
        }
      }
    }

    for (let i = state.layers.length - 1; i >= 0; i--) {
      const layer = state.layers[i];
      if (!layer.visible) continue;
      if (hitLayer(layer, p)) {
        select(layer.id);
        if (!layer.locked) {
          drag = { type: 'move', layer, dx: p.x - layer.cx, dy: p.y - layer.cy };
          capturePointer(e);
        }
        e.preventDefault();
        return;
      }
    }
    select(null);
  });

  canvas.addEventListener('pointermove', e => {
    if (!drag) {
      // Show what's grabbable before the user clicks.
      const p = pointerPos(e);
      const z = canvasScale();
      const l = selected();
      let cursor = 'default';
      if (l) {
        const rh = rotateHandlePos(l, z);
        if (Math.hypot(p.x - rh.x, p.y - rh.y) <= 11 * z) {
          cursor = 'grab';
        } else {
          for (const [sx, sy] of CORNERS) {
            const h = localToWorld(l, sx * l.w / 2, sy * l.h / 2);
            if (Math.hypot(p.x - h.x, p.y - h.y) <= 11 * z) {
              cursor = sx === sy ? 'nwse-resize' : 'nesw-resize';
              break;
            }
          }
          if (cursor === 'default' && hitLayer(l, p)) cursor = 'move';
        }
      }
      canvas.style.cursor = cursor;
      return;
    }
    const p = pointerPos(e);
    const l = drag.layer;

    if (drag.type === 'move') {
      l.cx = p.x - drag.dx;
      l.cy = p.y - drag.dy;
    } else if (drag.type === 'rotate') {
      let deg = Math.atan2(p.y - l.cy, p.x - l.cx) * 180 / Math.PI + 90;
      if (e.shiftKey) deg = Math.round(deg / 15) * 15;
      deg = ((deg + 180) % 360 + 360) % 360 - 180;
      l.rot = deg * Math.PI / 180;
    } else if (drag.type === 'resize') {
      const q = worldToLocal(l, p.x, p.y);
      const opp = worldToLocal(l, drag.oppWorld.x, drag.oppWorld.y);
      // Distance from the fixed opposite corner to the dragged corner is the
      // full width/height — not a half.
      let nw = Math.max(8, Math.abs(q.x - opp.x));
      let nh = Math.max(8, Math.abs(q.y - opp.y));
      if (e.shiftKey) {
        if (nw / nh > drag.aspect) nh = nw / drag.aspect;
        else nw = nh * drag.aspect;
      }
      const corner = {
        x: opp.x + Math.sign(q.x - opp.x || drag.sx) * nw,
        y: opp.y + Math.sign(q.y - opp.y || drag.sy) * nh,
      };
      const midLocal = {
        x: (opp.x + corner.x) / 2,
        y: (opp.y + corner.y) / 2,
      };
      const world = localToWorld(l, midLocal.x, midLocal.y);
      l.cx = world.x; l.cy = world.y;
      l.w = nw; l.h = nh;
    }

    syncInspector();
    renderCanvas();
  });

  function endDrag() {
    if (!drag) return;
    drag = null;
    commit();
    syncInspector();
    renderLayerList();
    renderCanvas();
  }
  canvas.addEventListener('pointerup', endDrag);
  canvas.addEventListener('pointercancel', endDrag);

  /* ── Background controls ───────────────────────────────── */
  function syncBackgroundUI() {
    const gradient = state.bg.mode === 'gradient';
    $('#bgColor2Row').hidden = !gradient;
    $('#bgAngleRow').hidden = !gradient;
    $$('#bgMode button').forEach(b => b.classList.toggle('active', b.dataset.mode === state.bg.mode));
    $('#bgColor1').value = state.bg.c1;
    $('#bgColor2').value = state.bg.c2;
    $('#bgAngle').value = state.bg.angle;
    $('#bgAngleOut').textContent = `${state.bg.angle}°`;
  }

  function bindBackground() {
    $$('#bgMode button').forEach(btn => {
      btn.addEventListener('click', () => {
        state.bg.mode = btn.dataset.mode;
        syncBackgroundUI(); renderCanvas(); commit();
      });
    });
    $('#bgColor1').addEventListener('input', e => { state.bg.c1 = e.target.value; renderCanvas(); });
    $('#bgColor1').addEventListener('change', commit);
    $('#bgColor2').addEventListener('input', e => { state.bg.c2 = e.target.value; renderCanvas(); });
    $('#bgColor2').addEventListener('change', commit);
    $('#bgAngle').addEventListener('input', e => {
      state.bg.angle = +e.target.value;
      $('#bgAngleOut').textContent = `${state.bg.angle}°`;
      renderCanvas();
    });
    $('#bgAngle').addEventListener('change', commit);
  }

  /* ── Resolution & zoom ─────────────────────────────────── */
  function applyResolution() {
    canvas.width = state.width;
    canvas.height = state.height;
    $('#customW').value = state.width;
    $('#customH').value = state.height;
    $('#statusRes').textContent = `${state.width} × ${state.height}`;
    fitCanvas();
    commit();
  }

  function bindResolution() {
    const select = $('#presetSelect');
    PRESETS.forEach((p, i) => {
      const opt = document.createElement('option');
      opt.value = String(i);
      opt.textContent = p[0];
      select.appendChild(opt);
    });
    const custom = document.createElement('option');
    custom.value = 'custom';
    custom.textContent = 'Custom size';
    select.appendChild(custom);

    select.addEventListener('change', () => {
      if (select.value === 'custom') return;
      const p = PRESETS[+select.value];
      state.width = p[1]; state.height = p[2];
      applyResolution();
    });
    $('#applySize').addEventListener('click', () => {
      state.width = clamp(Math.round(+$('#customW').value) || 1920, 320, 7680);
      state.height = clamp(Math.round(+$('#customH').value) || 1080, 320, 7680);
      select.value = 'custom';
      applyResolution();
      toast(`Canvas set to ${state.width} × ${state.height}`);
    });

    $('#zoomIn').addEventListener('click', () => { state.zoomFactor = clamp(state.zoomFactor * 1.25, .25, 5); fitCanvas(); });
    $('#zoomOut').addEventListener('click', () => { state.zoomFactor = clamp(state.zoomFactor / 1.25, .25, 5); fitCanvas(); });
    $('#zoomFit').addEventListener('click', () => { state.zoomFactor = 1; fitCanvas(); });
    window.addEventListener('resize', fitCanvas);
  }

  function fitCanvas() {
    const stage = $('#stage');
    const availW = Math.max(120, stage.clientWidth - 56);
    const availH = Math.max(120, stage.clientHeight - 56);
    const fit = Math.min(availW / state.width, availH / state.height);
    const displayW = Math.max(60, state.width * fit * state.zoomFactor);
    canvas.style.width = `${displayW}px`;
    canvas.style.height = `${displayW * state.height / state.width}px`;
    $('#zoomLabel').textContent = `${Math.round(displayW / state.width * 100)}%`;
    renderCanvas();
  }

  function updateStatus() {
    $('#statusSel').textContent = selected()
      ? `Selected: ${selected().name}`
      : `${state.layers.length} layer${state.layers.length === 1 ? '' : 's'}`;
  }

  /* ── History ───────────────────────────────────────────── */
  let history = [];
  let historyIndex = -1;

  function snapshot() {
    return {
      width: state.width, height: state.height,
      bg: { ...state.bg },
      selectedId: state.selectedId,
      layers: state.layers.map(l => ({ ...l, filters: { ...l.filters } })),
    };
  }

  function cloneLayer(l) { return { ...l, filters: { ...l.filters } }; }

  function restore(s) {
    state.width = s.width; state.height = s.height;
    state.bg = { ...s.bg };
    state.layers = s.layers.map(cloneLayer);
    state.selectedId = s.selectedId && state.layers.some(l => l.id === s.selectedId)
      ? s.selectedId : null;
    canvas.width = s.width; canvas.height = s.height;
    $('#customW').value = s.width; $('#customH').value = s.height;
    $('#statusRes').textContent = `${s.width} × ${s.height}`;
    syncBackgroundUI();
    fitCanvas();
    renderAll();
  }

  function commit() {
    history = history.slice(0, historyIndex + 1);
    history.push(snapshot());
    if (history.length > 80) history.shift();
    historyIndex = history.length - 1;
    updateHistoryButtons();
  }

  function undo() {
    if (historyIndex <= 0) return;
    restore(history[--historyIndex]);
    updateHistoryButtons();
  }
  function redo() {
    if (historyIndex >= history.length - 1) return;
    restore(history[++historyIndex]);
    updateHistoryButtons();
  }
  function updateHistoryButtons() {
    $('#undoBtn').disabled = historyIndex <= 0;
    $('#redoBtn').disabled = historyIndex >= history.length - 1;
  }

  /* ── Export ────────────────────────────────────────────── */
  function exportImage() {
    const out = document.createElement('canvas');
    out.width = state.width;
    out.height = state.height;
    drawScene(out.getContext('2d'), state.layers, state.width, state.height, state.bg);

    const format = $('#exportFormat').value;
    const type = format === 'png' ? 'image/png' : 'image/jpeg';
    const ext = format === 'png' ? 'png' : 'jpg';
    out.toBlob(blob => {
      if (!blob) { toast('Export failed'); return; }
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = `wallpaper-${state.width}x${state.height}.${ext}`;
      document.body.appendChild(a);
      a.click();
      a.remove();
      setTimeout(() => URL.revokeObjectURL(url), 1500);
      toast('Wallpaper saved');
    }, type, 0.94);
  }

  /* ── File input & drag/drop ────────────────────────────── */
  function bindFiles() {
    const input = $('#fileInput');
    $('#addBtn').addEventListener('click', () => input.click());
    $('#addBtn2').addEventListener('click', () => input.click());
    $('#emptyAddBtn').addEventListener('click', () => input.click());
    input.addEventListener('change', () => {
      addImages(input.files);
      input.value = '';
    });

    // prevent the browser from opening files dropped outside the stage
    document.addEventListener('dragover', e => e.preventDefault());
    document.addEventListener('drop', e => e.preventDefault());

    const stage = $('#stage');
    let depth = 0;
    stage.addEventListener('dragenter', e => {
      e.preventDefault(); depth++; stage.classList.add('dragover');
    });
    stage.addEventListener('dragover', e => e.preventDefault());
    stage.addEventListener('dragleave', e => {
      e.preventDefault(); if (--depth <= 0) { depth = 0; stage.classList.remove('dragover'); }
    });
    stage.addEventListener('drop', e => {
      e.preventDefault(); depth = 0; stage.classList.remove('dragover');
      if (e.dataTransfer?.files?.length) addImages(e.dataTransfer.files);
    });
  }

  /* ── Keyboard & misc UI ────────────────────────────────── */
  function bindKeys() {
    document.addEventListener('keydown', e => {
      const modal = $('#modal');
      if (!modal.hidden && e.key === 'Escape') { modal.hidden = true; return; }

      const tag = document.activeElement?.tagName;
      const typing = tag === 'INPUT' || tag === 'SELECT' || tag === 'TEXTAREA';
      const key = e.key.toLowerCase();

      if ((e.ctrlKey || e.metaKey) && key === 'z') {
        e.preventDefault();
        e.shiftKey ? redo() : undo();
        return;
      }
      if ((e.ctrlKey || e.metaKey) && key === 'd') {
        e.preventDefault(); duplicateLayer(); return;
      }
      if (typing) return;

      const l = selected();
      if (e.key === 'Escape') { select(null); }
      else if (key === 'f' && !e.ctrlKey && !e.metaKey && !e.altKey) {
        e.preventDefault(); fitSelected('fit');
      }
      else if ((e.key === 'Delete' || e.key === 'Backspace') && l) {
        e.preventDefault(); deleteLayer(l.id);
      } else if (l && !l.locked && e.key.startsWith('Arrow')) {
        e.preventDefault();
        const step = (e.shiftKey ? 10 : 1) * canvasScale();
        if (e.key === 'ArrowLeft') l.cx -= step;
        if (e.key === 'ArrowRight') l.cx += step;
        if (e.key === 'ArrowUp') l.cy -= step;
        if (e.key === 'ArrowDown') l.cy += step;
        syncInspector(); renderCanvas(); commit();
      }
    });

    $('#helpBtn').addEventListener('click', () => { $('#modal').hidden = false; });
    $$('#modal [data-close]').forEach(el => el.addEventListener('click', () => { $('#modal').hidden = true; }));
    $('#clearBtn').addEventListener('click', () => {
      if (!state.layers.length) return;
      state.layers = []; state.selectedId = null;
      commit(); renderAll(); toast('Canvas cleared — Ctrl+Z to undo');
    });
    $('#autoFitBtn').addEventListener('click', () => fitSelected('fit'));
    $('#arrangeFitBtn').addEventListener('click', () => fitSelected('fit'));
    $('#tileBtn').addEventListener('click', tileLayers);
    $('#exportBtn').addEventListener('click', exportImage);
    $('#undoBtn').addEventListener('click', undo);
    $('#redoBtn').addEventListener('click', redo);
  }

  function renderAll() {
    renderLayerList();
    syncInspector();
    syncBackgroundUI();
    $('#emptyState').hidden = state.layers.length > 0;
    renderCanvas();
  }

  /* ── Init ──────────────────────────────────────────────── */
  bindInspector();
  bindBackground();
  bindResolution();
  bindFiles();
  bindKeys();
  commit();
  renderAll();
  fitCanvas();
})();
