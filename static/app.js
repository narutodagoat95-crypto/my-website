const $ = (id) => document.getElementById(id);

const els = {
  dropzone: $('dropzone'), fileInput: $('fileInput'), dropEmpty: $('dropEmpty'),
  preview: $('preview'), fileGrid: $('fileGrid'), fileSummary: $('fileSummary'),
  clearAll: $('clearAll'),
  enhanceAutosave: $('enhanceAutosave'),
  autoSave: $('autoSave'), saveFolder: $('saveFolder'),
  newFolderBtn: $('newFolderBtn'), savePathHint: $('savePathHint'),
  savedNote: $('savedNote'), savedPath: $('savedPath'),
  openFolderBtn: $('openFolderBtn'),
  scaleGroup: $('scaleGroup'), denoise: $('denoise'), denoiseValue: $('denoiseValue'),
  sharpness: $('sharpness'), sharpnessValue: $('sharpnessValue'),
  enhanceBtn: $('enhanceBtn'), enhanceLabel: $('enhanceLabel'),
  statusPill: $('statusPill'), statusText: $('statusText'),
  emptyResult: $('emptyResult'), resultContent: $('resultContent'),
  imgBefore: $('imgBefore'), imgAfter: $('imgAfter'), compare: $('compare'),
  compareRange: $('compareRange'), sizeBefore: $('sizeBefore'), sizeAfter: $('sizeAfter'),
  downloadBtn: $('downloadBtn'), resetBtn: $('resetBtn'),
  batchContent: $('batchContent'), batchSummary: $('batchSummary'),
  resultGrid: $('resultGrid'), downloadAllBtn: $('downloadAllBtn'),
  loading: $('loading'), loadingDetail: $('loadingDetail'),
  progressTrack: $('progressTrack'), progressFill: $('progressFill'), toast: $('toast'),

  modeSwitch: $('modeSwitch'), inputTitle: $('inputTitle'), inputSubtitle: $('inputSubtitle'),
  enhanceOptions: $('enhanceOptions'), bgOptions: $('bgOptions'),
  bgSoftness: $('bgSoftness'), bgSoftnessValue: $('bgSoftnessValue'),
  bgFolder: $('bgFolder'), bgFolderHint: $('bgFolderHint'),
  outputTitle: $('outputTitle'), outputSubtitle: $('outputSubtitle'),
  emptyResultText: $('emptyResultText'),
  bgResultContent: $('bgResultContent'), bgPreview: $('bgPreview'), bgPreviewWrap: $('bgPreviewWrap'),
  bgSavedNote: $('bgSavedNote'), bgDownloadBtn: $('bgDownloadBtn'), bgResetBtn: $('bgResetBtn'),
  bgBatchContent: $('bgBatchContent'), bgBatchSummary: $('bgBatchSummary'),
  bgResultGrid: $('bgResultGrid'), bgBatchResetBtn: $('bgBatchResetBtn'),
};

const MAX_FILES = 20;
const MAX_BYTES = 25 * 1024 * 1024;

const state = {
  files: [],
  results: [],
  zipBlob: null,
  savedPath: null,
  scale: 4,
  engine: 'loading',
  mode: 'enhance',
  bgEngine: 'loading',
  bgResults: [],
  busy: false,
};
let nextId = 1;
let toastTimer;

function showToast(message) {
  els.toast.textContent = message;
  els.toast.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { els.toast.hidden = true; }, 7000);
}

function escapeHtml(value) {
  const node = document.createElement('div');
  node.textContent = value;
  return node.innerHTML;
}

function setSliderFill(input) {
  const min = Number(input.min), max = Number(input.max);
  input.style.setProperty('--fill', `${((Number(input.value) - min) / (max - min)) * 100}%`);
}

function updateButton() {
  const isBg = state.mode === 'bgremove';
  const ready = isBg ? state.bgEngine === 'ready'
    : (state.engine === 'ready' || state.engine === 'classic');
  els.enhanceBtn.disabled = !(ready && state.files.length > 0 && !state.busy);
  if (state.busy) els.enhanceLabel.textContent = isBg ? 'Removing…' : 'Enhancing…';
  else if (!ready) els.enhanceLabel.textContent = isBg ? 'Loading model…' : 'Preparing AI engine…';
  else {
    const n = state.files.length;
    if (isBg) {
      els.enhanceLabel.textContent = n === 0 ? 'Remove background'
        : n === 1 ? 'Remove 1 background' : `Remove ${n} backgrounds`;
    } else {
      els.enhanceLabel.textContent = n === 0 ? 'Enhance images'
        : n === 1 ? 'Enhance 1 image' : `Enhance ${n} images`;
    }
  }
}

function updateStatusPill() {
  if (state.mode === 'bgremove') {
    const stateClass = state.bgEngine === 'ready' ? 'ready'
      : state.bgEngine === 'error' ? 'classic' : 'loading';
    els.statusPill.className = `status-pill ${stateClass}`;
    els.statusText.textContent = state.bgEngine === 'ready' ? 'AI ready · u2netp'
      : state.bgEngine === 'error' ? 'Model unavailable' : 'Loading model…';
    return;
  }
  const stateClass = state.engine === 'ready' || state.engine === 'classic' ? state.engine : 'loading';
  els.statusPill.className = `status-pill ${stateClass}`;
  if (state.engine === 'loading') els.statusText.textContent = 'Loading AI model…';
  else if (state.engine === 'ready') {
    // device is filled in by the status response below
    els.statusText.textContent = `AI ready · ${(state.upscaleDevice || 'GPU').toUpperCase()}`;
  } else els.statusText.textContent = 'Classic mode';
}

async function pollStatus() {
  try {
    const [upscaleRes, bgRes] = await Promise.all([
      fetch('/api/status'), fetch('/api/bgremove/status'),
    ]);
    if (upscaleRes.ok) {
      const data = await upscaleRes.json();
      state.engine = data.state;
      state.upscaleDevice = data.device;
    }
    if (bgRes.ok) {
      const data = await bgRes.json();
      state.bgEngine = data.state;
      if (!els.bgFolder.value && data.output_dir) {
        els.bgFolder.placeholder = data.output_dir;
        els.bgFolderHint.dataset.default = data.output_dir;
      }
    }
    updateStatusPill();
    updateButton();
  } catch (_) { /* server may still be starting */ }
}

function readDimensions(file) {
  return new Promise((resolve, reject) => {
    const url = URL.createObjectURL(file);
    const img = new Image();
    img.onload = () => {
      URL.revokeObjectURL(url);
      resolve({ w: img.naturalWidth, h: img.naturalHeight });
    };
    img.onerror = () => { URL.revokeObjectURL(url); reject(new Error('Could not read image.')); };
    img.src = url;
  });
}

// ---------------------------------------------------------------- file queue
async function handleFiles(fileList) {
  for (const file of Array.from(fileList || [])) {
    if (state.files.length >= MAX_FILES) { showToast(`Maximum ${MAX_FILES} images per batch.`); break; }
    if (!file.type.startsWith('image/')) { showToast(`${file.name}: not an image.`); continue; }
    if (file.size > MAX_BYTES) { showToast(`${file.name}: larger than 25 MB.`); continue; }
    let dims;
    try { dims = await readDimensions(file); }
    catch (_) { showToast(`${file.name}: could not be read.`); continue; }
    if (Math.max(dims.w, dims.h) > 4000) { showToast(`${file.name}: exceeds 4000px per side.`); continue; }
    state.files.push({
      id: nextId++, file, url: URL.createObjectURL(file),
      name: file.name, dims,
    });
  }
  renderFiles();
  updateButton();
}

function renderFiles() {
  els.fileGrid.innerHTML = '';
  state.files.forEach((item) => {
    const tile = document.createElement('div');
    tile.className = 'file-item';
    tile.innerHTML =
      `<img src="${item.url}" alt="">` +
      `<div class="item-name">${escapeHtml(item.name)}</div>` +
      `<button type="button" class="icon-button" title="Remove" aria-label="Remove">×</button>`;
    tile.querySelector('button').addEventListener('click', (event) => {
      event.stopPropagation();
      removeFile(item.id);
    });
    els.fileGrid.appendChild(tile);
  });
  els.preview.hidden = state.files.length === 0;
  els.dropEmpty.hidden = state.files.length !== 0;
  const count = state.files.length;
  els.fileSummary.textContent = count
    ? `${count} image${count === 1 ? '' : 's'} selected · click a × to remove`
    : '';
}

function removeFile(id) {
  const index = state.files.findIndex((item) => item.id === id);
  if (index < 0) return;
  URL.revokeObjectURL(state.files[index].url);
  state.files.splice(index, 1);
  renderFiles();
  updateButton();
}

function clearFiles() {
  state.files.forEach((item) => URL.revokeObjectURL(item.url));
  state.files = [];
  els.fileInput.value = '';
  renderFiles();
  updateButton();
}

// ------------------------------------------------------------------ enhancing
function clearResults() {
  state.results.forEach((result) => URL.revokeObjectURL(result.url));
  state.results = [];
  state.zipBlob = null;
}

function clearBgResults() {
  state.bgResults.forEach((result) => URL.revokeObjectURL(result.url));
  state.bgResults = [];
}

function hideAllResults() {
  els.emptyResult.hidden = true;
  els.resultContent.hidden = true;
  els.batchContent.hidden = true;
  els.savedNote.hidden = true;
  els.bgResultContent.hidden = true;
  els.bgBatchContent.hidden = true;
  els.bgSavedNote.hidden = true;
}

function setMode(mode) {
  if (state.busy || mode === state.mode) return;
  state.mode = mode;
  const isBg = mode === 'bgremove';
  els.modeSwitch.querySelectorAll('button').forEach((button) => {
    const active = button.dataset.mode === mode;
    button.classList.toggle('active', active);
    button.setAttribute('aria-selected', String(active));
  });
  els.enhanceOptions.hidden = isBg;
  els.bgOptions.hidden = !isBg;
  els.enhanceAutosave.hidden = isBg;
  els.inputTitle.textContent = 'Your image';
  els.inputSubtitle.textContent = isBg
    ? 'Upload a photo to cut out its background' : 'Upload a photo or screenshot to enhance';
  els.outputTitle.textContent = isBg ? 'Cutout' : 'Result';
  els.outputSubtitle.textContent = isBg
    ? 'Transparent PNG — saved automatically' : 'Drag the slider to compare before and after';
  els.emptyResultText.textContent = isBg
    ? 'Your background-free image will appear here'
    : 'Your enhanced image will appear here';
  clearResults();
  clearBgResults();
  hideAllResults();
  els.emptyResult.hidden = false;
  updateStatusPill();
  updateButton();
}

function baseName(name) {
  return name.replace(/\.[^.]+$/, '') || 'image';
}

// The backend ZIP uses STORE (no compression), so entries can be read directly.
function parseStoredZip(buffer) {
  const bytes = new Uint8Array(buffer);
  const view = new DataView(bytes.buffer);
  const entries = [];
  let offset = 0;
  while (offset + 30 <= bytes.length && view.getUint32(offset, true) === 0x04034b50) {
    const nameLength = view.getUint16(offset + 26, true);
    const extraLength = view.getUint16(offset + 28, true);
    const size = view.getUint32(offset + 18, true);
    const name = new TextDecoder().decode(bytes.subarray(offset + 30, offset + 30 + nameLength));
    const start = offset + 30 + nameLength + extraLength;
    entries.push({ name, bytes: bytes.subarray(start, start + size) });
    offset = start + size;
  }
  return entries;
}

function pngDimensions(bytes) {
  if (bytes.length < 24) return null;
  const view = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  return { w: view.getUint32(16), h: view.getUint32(20) };
}

function suggestFolderName() {
  const date = new Date();
  const pad = (value) => String(value).padStart(2, '0');
  return `enhanced-${date.getFullYear()}${pad(date.getMonth() + 1)}${pad(date.getDate())}-${pad(date.getHours())}${pad(date.getMinutes())}${pad(date.getSeconds())}`;
}

function updateSaveControls() {
  const enabled = els.autoSave.checked;
  els.saveFolder.disabled = !enabled;
  els.newFolderBtn.disabled = !enabled;
}

function updateSaveHint() {
  const name = els.saveFolder.value.trim() || '(auto)';
  els.savePathHint.textContent = `outputs/${name}`;
}

function showSaved(path) {
  els.savedPath.textContent = path;
  els.savedNote.hidden = false;
}

async function enhanceAll() {
  if (!state.files.length || state.busy) return;
  state.busy = true;
  updateButton();

  clearResults();
  state.savedPath = null;
  els.savedNote.hidden = true;
  const total = state.files.length;
  const isBatch = total > 1;
  els.progressTrack.hidden = !isBatch;
  els.progressFill.classList.toggle('indeterminate', isBatch);
  els.progressFill.style.width = isBatch ? '' : '0%';
  els.loading.hidden = false;
  els.emptyResult.hidden = true;
  els.resultContent.hidden = true;
  els.batchContent.hidden = true;

  const warnings = new Set();
  const failures = [];

  async function runBatch() {
    els.loadingDetail.textContent =
      `Enhancing ${total} images in one GPU pass — much faster than doing them one at a time.`;
    const form = new FormData();
    state.files.forEach((item) => form.append('files', item.file, item.name));
    form.append('scale', String(state.scale));
    form.append('denoise', els.denoise.value);
    form.append('sharpness', els.sharpness.value);
    form.append('save', els.autoSave.checked ? 'true' : 'false');
    form.append('folder', els.saveFolder.value);
    try {
      const response = await fetch('/api/enhance/batch', { method: 'POST', body: form });
      if (!response.ok) {
        let detail = `Batch request failed (${response.status}).`;
        try { detail = (await response.json()).detail || detail; } catch (_) {}
        failures.push(detail);
        return false;
      }
      const warning = response.headers.get('X-Warning') || '';
      if (warning) warnings.add(warning);
      state.savedPath = response.headers.get('X-Saved-Path') || null;
      const zip = await response.blob();
      const entries = parseStoredZip(await zip.arrayBuffer());
      if (!entries.length) { failures.push('The batch archive was empty.'); return false; }
      entries.forEach((entry, index) => {
        const blob = new Blob([entry.bytes], { type: 'image/png' });
        const dimensions = pngDimensions(entry.bytes);
        const source = state.files[index];
        state.results.push({
          name: source ? source.name : entry.name,
          beforeUrl: source ? source.url : '',
          beforeSize: source ? `${source.dims.w}x${source.dims.h}` : '',
          outputSize: dimensions ? `${dimensions.w}x${dimensions.h}` : '',
          blob,
          url: URL.createObjectURL(blob),
        });
      });
      state.zipBlob = zip;
      return true;
    } catch (err) {
      failures.push(err.message);
      return false;
    }
  }

  async function runOneByOne() {
    els.progressFill.classList.remove('indeterminate');
    for (let i = 0; i < total; i += 1) {
      const item = state.files[i];
      els.loadingDetail.textContent = isBatch
        ? `Enhancing image ${i + 1} of ${total} — ${item.name}`
        : 'Running AI super-resolution. On a CPU this can take 15–60 seconds.';
      els.progressFill.style.width = `${Math.round((i / total) * 100)}%`;

      const form = new FormData();
      form.append('file', item.file, item.name);
      form.append('scale', String(state.scale));
      form.append('denoise', els.denoise.value);
      form.append('sharpness', els.sharpness.value);
      form.append('save', els.autoSave.checked ? 'true' : 'false');
      form.append('folder', els.saveFolder.value);

      try {
        const response = await fetch('/api/enhance', { method: 'POST', body: form });
        if (!response.ok) {
          let detail = `Request failed (${response.status}).`;
          try { detail = (await response.json()).detail || detail; } catch (_) {}
          throw new Error(detail);
        }
        const blob = await response.blob();
        const warning = response.headers.get('X-Warning') || '';
        if (warning) warnings.add(warning);
        state.savedPath = response.headers.get('X-Saved-Path') || state.savedPath;
        state.results.push({
          name: item.name,
          beforeUrl: item.url,
          beforeSize: response.headers.get('X-Original-Size') || '',
          outputSize: response.headers.get('X-Output-Size') || '',
          blob,
          url: URL.createObjectURL(blob),
        });
      } catch (err) {
        failures.push(`${item.name}: ${err.message}`);
      }
    }
  }

  const batched = isBatch ? await runBatch() : false;
  if (!batched) {
    clearResults();
    failures.length = 0;
    await runOneByOne();
  }
  els.progressFill.classList.remove('indeterminate');
  els.progressFill.style.width = '100%';

  if (!state.results.length) {
    els.emptyResult.hidden = false;
    showToast(failures[0] || 'No images could be enhanced.');
  } else if (!isBatch && state.results.length === 1) {
    renderSingle(state.results[0]);
  } else {
    renderBatch();
  }

  if (state.savedPath) {
    showSaved(state.savedPath);
    els.saveFolder.value = suggestFolderName();
    updateSaveHint();
  }

  if (failures.length) showToast(`${failures.length} image(s) failed: ${failures[0]}`);
  else if (warnings.size) showToast([...warnings][0]);

  els.loading.hidden = true;
  state.busy = false;
  updateButton();
}

// -------------------------------------------------------- background removal
async function removeBackgrounds() {
  if (!state.files.length || state.busy || state.mode !== 'bgremove') return;
  state.busy = true;
  updateButton();

  clearBgResults();
  const total = state.files.length;
  const isBatch = total > 1;
  els.progressTrack.hidden = false;
  els.progressFill.classList.remove('indeterminate');
  els.progressFill.style.width = '0%';
  els.loading.hidden = false;
  hideAllResults();

  const failures = [];
  for (let i = 0; i < total; i += 1) {
    const item = state.files[i];
    els.loadingDetail.textContent = isBatch
      ? `Removing background ${i + 1} of ${total} — ${item.name}`
      : 'Running the fast u2netp model. Transparent PNGs are auto-saved.';
    els.progressFill.style.width = `${Math.round((i / total) * 100)}%`;

    const form = new FormData();
    form.append('file', item.file, item.name);
    form.append('softness', els.bgSoftness.value);
    const folder = els.bgFolder.value.trim();
    if (folder) form.append('output_dir', folder);

    try {
      const response = await fetch('/api/bgremove', { method: 'POST', body: form });
      if (!response.ok) {
        let detail = `Request failed (${response.status}).`;
        try { detail = (await response.json()).detail || detail; } catch (_) {}
        throw new Error(detail);
      }
      const blob = await response.blob();
      state.bgResults.push({
        name: item.name,
        beforeUrl: item.url,
        beforeSize: `${item.dims.w}x${item.dims.h}`,
        blob,
        url: URL.createObjectURL(blob),
        savedPath: decodeURIComponent(response.headers.get('X-Saved-Path') || ''),
      });
    } catch (err) {
      failures.push(`${item.name}: ${err.message}`);
    }
  }
  els.progressFill.style.width = '100%';

  if (!state.bgResults.length) {
    els.emptyResult.hidden = false;
    showToast(failures[0] || 'No backgrounds could be removed.');
  } else if (!isBatch && state.bgResults.length === 1) {
    renderBgSingle(state.bgResults[0]);
  } else {
    renderBgBatch();
  }
  if (failures.length) showToast(`${failures.length} image(s) failed: ${failures[0]}`);

  els.loading.hidden = true;
  state.busy = false;
  updateButton();
}

function renderBgSingle(result) {
  els.bgPreview.src = result.url;
  els.bgPreviewWrap.style.aspectRatio = `${result.beforeSize.split('x').join(' / ')}`;
  els.bgSavedNote.textContent = result.savedPath
    ? `Auto-saved to: ${result.savedPath}` : 'Done. Download the PNG below.';
  els.bgDownloadBtn.href = result.url;
  els.bgDownloadBtn.download = `${baseName(result.name)}-no-bg.png`;
  els.bgResultContent.hidden = false;
  els.bgResultContent.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

function createBgResultCard(result) {
  const card = document.createElement('div');
  card.className = 'result-card';
  card.innerHTML =
    `<div class="checker"><img class="bg-preview" src="${result.url}" alt="Cutout of ${escapeHtml(result.name)}"></div>` +
    `<div class="bg-result-card-foot">` +
      `<span>${escapeHtml(result.name)} · ${result.beforeSize}</span>` +
      `<span>Saved: ${escapeHtml(result.savedPath)}</span>` +
      `<a href="${result.url}" download="${escapeHtml(baseName(result.name))}-no-bg.png">Download</a>` +
    `</div>`;
  return card;
}

function renderBgBatch() {
  els.bgResultGrid.innerHTML = '';
  state.bgResults.forEach((result) => els.bgResultGrid.appendChild(createBgResultCard(result)));
  els.bgBatchSummary.textContent =
    `${state.bgResults.length} of ${state.files.length} image${state.files.length === 1 ? '' : 's'} processed · saved to ${state.bgResults[0].savedPath ? state.bgResults[0].savedPath.slice(0, 60) + '…' : 'folder'}`;
  els.bgBatchContent.hidden = false;
  els.bgBatchContent.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

function renderSingle(result) {
  els.imgBefore.src = result.beforeUrl;
  els.imgAfter.src = result.url;
  const [w, h] = result.outputSize.split('x').map(Number);
  if (w && h) els.compare.style.aspectRatio = `${w} / ${h}`;
  els.sizeBefore.textContent = result.beforeSize;
  els.sizeAfter.textContent = result.outputSize;
  els.downloadBtn.href = result.url;
  els.downloadBtn.download = `${baseName(result.name)}-enhanced.png`;
  els.compare.style.setProperty('--pos', '50%');
  els.compareRange.value = 50;
  els.resultContent.hidden = false;
  els.resultContent.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

function createResultCard(result) {
  const [w, h] = result.outputSize.split('x').map(Number);
  const card = document.createElement('div');
  card.className = 'result-card';
  card.innerHTML =
    `<div class="compare" style="--pos:50%;${w && h ? `aspect-ratio:${w} / ${h};` : ''}">` +
      `<img class="compare-img" src="${result.url}" alt="Enhanced ${escapeHtml(result.name)}">` +
      `<div class="compare-after"><img class="compare-img" src="${result.beforeUrl}" alt="Original"></div>` +
      `<div class="compare-tag tag-before">Original</div>` +
      `<div class="compare-tag tag-after">Enhanced</div>` +
      `<div class="compare-divider"><span>↔</span></div>` +
      `<input type="range" min="0" max="100" value="50" aria-label="Compare before and after">` +
    `</div>` +
    `<div class="result-card-foot">` +
      `<span>${escapeHtml(result.name)} · ${result.beforeSize} → ${result.outputSize}</span>` +
      `<a href="${result.url}" download="${escapeHtml(baseName(result.name))}-enhanced.png">Download</a>` +
    `</div>`;
  const range = card.querySelector('input');
  const compare = card.querySelector('.compare');
  range.addEventListener('input', () => compare.style.setProperty('--pos', `${range.value}%`));
  return card;
}

function renderBatch() {
  els.resultGrid.innerHTML = '';
  state.results.forEach((result) => els.resultGrid.appendChild(createResultCard(result)));
  els.batchSummary.textContent =
    `${state.results.length} of ${state.files.length} image${state.files.length === 1 ? '' : 's'} enhanced`;
  els.batchContent.hidden = false;
  els.batchContent.scrollIntoView({ behavior: 'smooth', block: 'nearest' });
}

// ------------------------------------------------------------- ZIP (store-only)
const CRC_TABLE = (() => {
  const table = new Uint32Array(256);
  for (let n = 0; n < 256; n += 1) {
    let c = n;
    for (let k = 0; k < 8; k += 1) c = (c & 1) ? (0xEDB88320 ^ (c >>> 1)) : (c >>> 1);
    table[n] = c >>> 0;
  }
  return table;
})();

function crc32(bytes) {
  let crc = 0xFFFFFFFF;
  for (let i = 0; i < bytes.length; i += 1) {
    crc = CRC_TABLE[(crc ^ bytes[i]) & 0xFF] ^ (crc >>> 8);
  }
  return (crc ^ 0xFFFFFFFF) >>> 0;
}

function makeZip(entries) {
  const encoder = new TextEncoder();
  const parts = [];
  const central = [];
  let offset = 0;

  entries.forEach((entry) => {
    const name = encoder.encode(entry.name);
    const data = entry.data;
    const crc = crc32(data);

    const local = new Uint8Array(30 + name.length);
    const lv = new DataView(local.buffer);
    lv.setUint32(0, 0x04034b50, true);
    lv.setUint16(4, 20, true);
    lv.setUint16(6, 0x0800, true);
    lv.setUint16(8, 0, true);
    lv.setUint32(14, crc, true);
    lv.setUint32(18, data.length, true);
    lv.setUint32(22, data.length, true);
    lv.setUint16(26, name.length, true);
    local.set(name, 30);
    parts.push(local, data);

    const record = new Uint8Array(46 + name.length);
    const cv = new DataView(record.buffer);
    cv.setUint32(0, 0x02014b50, true);
    cv.setUint16(4, 20, true);
    cv.setUint16(6, 20, true);
    cv.setUint16(8, 0x0800, true);
    cv.setUint16(10, 0, true);
    cv.setUint32(16, crc, true);
    cv.setUint32(20, data.length, true);
    cv.setUint32(24, data.length, true);
    cv.setUint16(28, name.length, true);
    cv.setUint32(42, offset, true);
    record.set(name, 46);
    central.push(record);

    offset += local.length + data.length;
  });

  const centralSize = central.reduce((sum, record) => sum + record.length, 0);
  const end = new Uint8Array(22);
  const ev = new DataView(end.buffer);
  ev.setUint32(0, 0x06054b50, true);
  ev.setUint16(8, entries.length, true);
  ev.setUint16(10, entries.length, true);
  ev.setUint32(12, centralSize, true);
  ev.setUint32(16, offset, true);

  return new Blob([...parts, ...central, end], { type: 'application/zip' });
}

async function downloadAll() {
  if (!state.results.length) return;
  let blob = state.zipBlob;
  if (!blob) {
    const entries = await Promise.all(state.results.map(async (result, index) => ({
      name: `enhanced_${String(index + 1).padStart(3, '0')}.png`,
      data: new Uint8Array(await result.blob.arrayBuffer()),
    })));
    blob = makeZip(entries);
  }
  const url = URL.createObjectURL(blob);
  const link = document.createElement('a');
  link.href = url;
  link.download = 'enhanced-images.zip';
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 10000);
}

// -------------------------------------------------------------------- events
els.dropzone.addEventListener('click', (event) => {
  if (event.target.closest('#clearAll') || event.target.closest('.icon-button')) return;
  els.fileInput.click();
});
els.dropzone.addEventListener('keydown', (event) => {
  if (event.key === 'Enter' || event.key === ' ') { event.preventDefault(); els.fileInput.click(); }
});
els.fileInput.addEventListener('change', (event) => handleFiles(event.target.files));
els.clearAll.addEventListener('click', (event) => {
  event.stopPropagation();
  clearFiles();
  clearResults();
  clearBgResults();
  els.fileGrid.innerHTML = '';
  hideAllResults();
  els.emptyResult.hidden = false;
});

['dragenter', 'dragover'].forEach((type) => els.dropzone.addEventListener(type, (event) => {
  event.preventDefault(); els.dropzone.classList.add('dragging');
}));
['dragleave', 'drop'].forEach((type) => els.dropzone.addEventListener(type, (event) => {
  event.preventDefault(); els.dropzone.classList.remove('dragging');
}));
els.dropzone.addEventListener('drop', (event) => handleFiles(event.dataTransfer.files));

els.scaleGroup.addEventListener('click', (event) => {
  const button = event.target.closest('button[data-scale]');
  if (!button) return;
  state.scale = Number(button.dataset.scale);
  els.scaleGroup.querySelectorAll('button').forEach((b) => b.classList.toggle('active', b === button));
});
els.denoise.addEventListener('input', () => {
  setSliderFill(els.denoise);
  const value = Number(els.denoise.value);
  els.denoiseValue.textContent = value === 0 ? 'off' : `${Math.round(value * 100)}%`;
});
els.sharpness.addEventListener('input', () => {
  setSliderFill(els.sharpness);
  els.sharpnessValue.textContent = `${Math.round(Number(els.sharpness.value) * 100)}%`;
});
els.compareRange.addEventListener('input', () => {
  els.compare.style.setProperty('--pos', `${els.compareRange.value}%`);
});
els.enhanceBtn.addEventListener('click', () => {
  if (state.mode === 'bgremove') removeBackgrounds();
  else enhanceAll();
});
els.downloadAllBtn.addEventListener('click', downloadAll);
function resetAll() {
  clearFiles();
  clearResults();
  clearBgResults();
  hideAllResults();
  els.emptyResult.hidden = false;
}
els.resetBtn.addEventListener('click', () => {
  resetAll();
  els.dropzone.scrollIntoView({ behavior: 'smooth', block: 'center' });
});
els.bgResetBtn.addEventListener('click', () => {
  resetAll();
  els.dropzone.scrollIntoView({ behavior: 'smooth', block: 'center' });
});
els.bgBatchResetBtn.addEventListener('click', () => {
  resetAll();
  els.dropzone.scrollIntoView({ behavior: 'smooth', block: 'center' });
});

els.modeSwitch.addEventListener('click', (event) => {
  const button = event.target.closest('button[data-mode]');
  if (button) setMode(button.dataset.mode);
});
els.bgSoftness.addEventListener('input', () => {
  setSliderFill(els.bgSoftness);
  els.bgSoftnessValue.textContent = `${Math.round(Number(els.bgSoftness.value) * 100)}%`;
});
els.bgFolder.addEventListener('change', () => {
  try { localStorage.setItem('pixellift.bgFolder', els.bgFolder.value); } catch (_) {}
});
const savedFolder = (() => { try { return localStorage.getItem('pixellift.bgFolder') || ''; } catch (_) { return ''; } })();
if (savedFolder) els.bgFolder.value = savedFolder;
try {
  const savedSaveFolder = localStorage.getItem('pixellift.saveFolder');
  if (savedSaveFolder) els.saveFolder.value = savedSaveFolder;
} catch (_) {}

els.saveFolder.value = suggestFolderName();
updateSaveHint();
updateSaveControls();
els.saveFolder.addEventListener('input', () => {
  try { localStorage.setItem('pixellift.saveFolder', els.saveFolder.value); } catch (_) {}
  updateSaveHint();
});
els.autoSave.addEventListener('change', updateSaveControls);
els.newFolderBtn.addEventListener('click', () => {
  els.saveFolder.value = suggestFolderName();
  updateSaveHint();
});
els.openFolderBtn.addEventListener('click', async () => {
  const folder = els.savedPath.textContent.replace(/^outputs\//, '');
  const form = new FormData();
  form.append('folder', folder);
  try {
    const response = await fetch('/api/open-folder', { method: 'POST', body: form });
    if (!response.ok) {
      let detail = 'Could not open the folder.';
      try { detail = (await response.json()).detail || detail; } catch (_) {}
      throw new Error(detail);
    }
  } catch (err) {
    showToast(err.message);
  }
});

setSliderFill(els.denoise);
setSliderFill(els.sharpness);
setSliderFill(els.bgSoftness);
pollStatus();
setInterval(pollStatus, 2000);
