/**
 * SDES Simulation IDE — Frontend Application
 * =============================================
 * Handles: navigation, doc rendering/editing, source browsing,
 * block diagram rendering, telemetry chart updates, and WebSocket.
 */

// =====================================================================
// STATE
// =====================================================================
const state = {
    currentPage: 'overview',
    simRunning: false,
    simPaused: false,
    speedMultiplier: 1,
    ws: null,
    reconnectTimer: null,
    telemetry: {},
    editingDoc: null,
    charts: { speed: [], soc: [], motorTemp: [], power: [] },
    chartMaxPoints: 200,
};

// Doc files mapped to pages
const DOC_MAP = {
    requirements: '01_Systems_Decomposition.md',
    design: '01_Systems_Decomposition.md',
    sysml: '03_SysML_Diagrams.md',
    safety: '04_Safety_Analysis.md',
};

// =====================================================================
// INITIALIZATION
// =====================================================================
document.addEventListener('DOMContentLoaded', () => {
    setupNavigation();
    setupSimControls();
    setupTelemetryPanel();
    loadOverview();
    connectWebSocket();
    initBlockDiagram();
    initScenarioBuilder();
    requestAnimationFrame(renderLoop);
});

// =====================================================================
// NAVIGATION
// =====================================================================
function setupNavigation() {
    document.querySelectorAll('.chapter').forEach(ch => {
        ch.addEventListener('click', () => {
            const page = ch.dataset.page;
            navigateTo(page);
        });
    });
}

function navigateTo(page) {
    // Update active chapter
    document.querySelectorAll('.chapter').forEach(c => c.classList.remove('active'));
    const activeChapter = document.querySelector(`.chapter[data-page="${page}"]`);
    if (activeChapter) activeChapter.classList.add('active');

    // Show page
    document.querySelectorAll('.page').forEach(p => p.classList.remove('active'));
    const pageEl = document.getElementById(`page-${page}`);
    if (pageEl) pageEl.classList.add('active');

    state.currentPage = page;

    // Load content on first visit
    if (DOC_MAP[page]) loadDoc(page, DOC_MAP[page]);
    if (page === 'source') loadFileTree();
    if (page === 'config') loadConfig();
    if (page === 'simulation') resizeBlockCanvas();
}

// =====================================================================
// DOCUMENT LOADING & EDITING
// =====================================================================
async function loadOverview() {
    try {
        const res = await fetch('/api/readme');
        const data = await res.json();
        const el = document.getElementById('readme-content');
        el.innerHTML = renderMarkdown(data.content);
        await processMermaidBlocks(el);
    } catch {
        document.getElementById('readme-content').innerHTML = '<p>Could not load README.</p>';
    }
}

async function loadDoc(pageKey, filename) {
    const container = document.getElementById(`doc-${pageKey}`);
    if (!container || container.dataset.loaded) return;

    try {
        const res = await fetch(`/api/docs/${filename}`);
        const data = await res.json();
        container.innerHTML = renderMarkdown(data.content);
        container.dataset.loaded = 'true';
        container.dataset.rawContent = data.content;
        await processMermaidBlocks(container);
    } catch {
        container.innerHTML = '<p>Could not load document.</p>';
    }
}

function renderMarkdown(md) {
    if (typeof marked !== 'undefined') {
        return marked.parse(md);
    }
    // Fallback: basic rendering
    return md
        .replace(/^### (.*$)/gm, '<h3>$1</h3>')
        .replace(/^## (.*$)/gm, '<h2>$1</h2>')
        .replace(/^# (.*$)/gm, '<h1>$1</h1>')
        .replace(/\*\*(.*?)\*\*/g, '<strong>$1</strong>')
        .replace(/\*(.*?)\*/g, '<em>$1</em>')
        .replace(/`(.*?)`/g, '<code>$1</code>')
        .replace(/\n/g, '<br>');
}

/**
 * Post-process rendered HTML to find mermaid code blocks and convert
 * them into interactive diagrams with a Diagram / Code toggle.
 */
let mermaidCounter = 0;

async function processMermaidBlocks(containerEl) {
    if (typeof mermaid === 'undefined') return;

    // Ensure fonts are loaded so Mermaid calculates correct text dimensions
    try {
        await document.fonts.ready;
        await new Promise(r => setTimeout(r, 100)); // Shield against layout thrashing
    } catch (e) { /* ignore */ }

    // Find all <pre><code class="language-mermaid"> blocks
    const codeBlocks = containerEl.querySelectorAll('code.language-mermaid');
    if (codeBlocks.length === 0) return;

    for (const codeEl of codeBlocks) {
        const preEl = codeEl.parentElement;
        const mermaidSrc = codeEl.textContent.trim();
        const id = `mermaid-${++mermaidCounter}`;

        // Create wrapper
        const wrapper = document.createElement('div');
        wrapper.className = 'mermaid-wrapper';

        // Toggle bar
        const toggleBar = document.createElement('div');
        toggleBar.className = 'mermaid-toggle-bar';
        toggleBar.innerHTML = `
            <button class="mermaid-toggle-btn active" data-view="diagram">📊 Diagram</button>
            <button class="mermaid-toggle-btn" data-view="code">💻 Code</button>
        `;

        // Diagram container
        const diagramDiv = document.createElement('div');
        diagramDiv.className = 'mermaid-diagram active';
        diagramDiv.id = id;

        // Code container (hidden by default)
        const codeDiv = document.createElement('div');
        codeDiv.className = 'mermaid-code-view';
        codeDiv.innerHTML = `<pre><code>${escapeHtml(mermaidSrc)}</code></pre>`;

        wrapper.appendChild(toggleBar);
        wrapper.appendChild(diagramDiv);
        wrapper.appendChild(codeDiv);

        // Replace <pre> with wrapper
        preEl.replaceWith(wrapper);

        // Render the diagram
        try {
            const { svg } = await mermaid.render(id + '-svg', mermaidSrc);
            diagramDiv.innerHTML = svg;
        } catch (err) {
            diagramDiv.innerHTML = `<p style="color:var(--accent-red);">⚠ Mermaid render error: ${err.message}</p>`;
        }

        // Toggle listeners
        toggleBar.querySelectorAll('.mermaid-toggle-btn').forEach(btn => {
            btn.addEventListener('click', () => {
                toggleBar.querySelectorAll('.mermaid-toggle-btn').forEach(b => b.classList.remove('active'));
                btn.classList.add('active');
                const view = btn.dataset.view;
                if (view === 'diagram') {
                    diagramDiv.classList.add('active');
                    codeDiv.classList.remove('active');
                } else {
                    diagramDiv.classList.remove('active');
                    codeDiv.classList.add('active');
                }
            });
        });
    }
}

// Edit/Save buttons
document.addEventListener('click', (e) => {
    if (e.target.classList.contains('edit-btn')) {
        const doc = e.target.dataset.doc;
        const page = state.currentPage;
        const container = document.getElementById(`doc-${page}`);
        if (!container) return;

        const raw = container.dataset.rawContent || container.textContent;
        container.innerHTML = `<textarea class="doc-editor" id="editor-${page}">${escapeHtml(raw)}</textarea>`;

        e.target.classList.add('hidden');
        e.target.parentElement.querySelector('.save-btn').classList.remove('hidden');
        state.editingDoc = doc;
    }

    if (e.target.classList.contains('save-btn')) {
        const doc = e.target.dataset.doc;
        const page = state.currentPage;
        const editor = document.getElementById(`editor-${page}`);
        if (!editor) return;

        const content = editor.value;
        saveDoc(doc, content, page);

        e.target.classList.add('hidden');
        e.target.parentElement.querySelector('.edit-btn').classList.remove('hidden');
        state.editingDoc = null;
    }
});

async function saveDoc(filename, content, pageKey) {
    try {
        await fetch(`/api/docs/${filename}`, {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ content }),
        });

        // Re-render
        const container = document.getElementById(`doc-${pageKey}`);
        container.innerHTML = renderMarkdown(content);
        container.dataset.rawContent = content;
        showToast('Document saved ✓');
    } catch {
        showToast('Save failed!', 'error');
    }
}

function escapeHtml(str) {
    return str.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;');
}

// =====================================================================
// SOURCE CODE BROWSER
// =====================================================================
async function loadFileTree() {
    const tree = document.getElementById('file-tree');
    if (tree.dataset.loaded) return;

    try {
        const res = await fetch('/api/source');
        const data = await res.json();

        let html = '';
        let currentDir = '';

        data.files.forEach(f => {
            const parts = f.path.split('/');
            const dir = parts.slice(0, -1).join('/');
            const filename = parts[parts.length - 1];

            if (dir !== currentDir) {
                currentDir = dir;
                html += `<div class="file-tree-dir">📁 ${dir || 'root'}</div>`;
            }
            html += `<div class="file-tree-item" data-path="${f.path}">🐍 ${filename}</div>`;
        });

        tree.innerHTML = html;
        tree.dataset.loaded = 'true';

        tree.querySelectorAll('.file-tree-item').forEach(item => {
            item.addEventListener('click', () => loadSourceFile(item.dataset.path));
        });
    } catch {
        tree.innerHTML = '<p class="loading-text">Failed to load.</p>';
    }
}

async function loadSourceFile(path) {
    document.querySelectorAll('.file-tree-item').forEach(i => i.classList.remove('active'));
    const active = document.querySelector(`.file-tree-item[data-path="${path}"]`);
    if (active) active.classList.add('active');

    document.getElementById('source-filename').textContent = path;

    try {
        const res = await fetch(`/api/source/${path}`);
        const data = await res.json();
        document.getElementById('source-code').textContent = data.content;
    } catch {
        document.getElementById('source-code').textContent = '// Failed to load file';
    }
}

// =====================================================================
// CONFIG PAGE
// =====================================================================
async function loadConfig() {
    const el = document.getElementById('config-content');
    if (el.dataset.loaded) return;

    try {
        const res = await fetch('/api/config');
        const data = await res.json();
        el.textContent = data.content;
        el.dataset.loaded = 'true';
        el.dataset.rawContent = data.content;
    } catch {
        el.textContent = '# Failed to load config';
    }
}

document.getElementById('config-edit-btn')?.addEventListener('click', () => {
    const el = document.getElementById('config-content');
    const raw = el.dataset.rawContent || el.textContent;
    const parent = el.parentElement;

    const editor = document.createElement('textarea');
    editor.className = 'doc-editor';
    editor.id = 'config-editor';
    editor.value = raw;
    parent.replaceChild(editor, el);

    document.getElementById('config-edit-btn').classList.add('hidden');
    document.getElementById('config-save-btn').classList.remove('hidden');
});

document.getElementById('config-save-btn')?.addEventListener('click', async () => {
    const editor = document.getElementById('config-editor');
    const content = editor.value;

    try {
        await fetch('/api/config', {
            method: 'PUT',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify({ content }),
        });

        const pre = document.createElement('pre');
        pre.className = 'source-code config-code';
        pre.id = 'config-content';
        pre.textContent = content;
        pre.dataset.loaded = 'true';
        pre.dataset.rawContent = content;

        editor.parentElement.replaceChild(pre, editor);
        document.getElementById('config-save-btn').classList.add('hidden');
        document.getElementById('config-edit-btn').classList.remove('hidden');
        showToast('Config saved ✓');
    } catch {
        showToast('Save failed!', 'error');
    }
});

// =====================================================================
// SIMULATION CONTROLS
// =====================================================================
function setupSimControls() {
    document.getElementById('btn-start').addEventListener('click', async () => {
        await fetch('/api/sim/start', { method: 'POST' });
        state.simRunning = true;
        updateSimUI();
    });

    document.getElementById('btn-stop').addEventListener('click', async () => {
        await fetch('/api/sim/stop', { method: 'POST' });
        state.simRunning = false;
        updateSimUI();
    });

    document.querySelectorAll('.speed-btn').forEach(btn => {
        btn.addEventListener('click', () => {
            document.querySelectorAll('.speed-btn').forEach(b => b.classList.remove('active'));
            btn.classList.add('active');
            state.speedMultiplier = parseInt(btn.dataset.speed);
        });
    });
}

function updateSimUI() {
    const startBtn = document.getElementById('btn-start');
    const stopBtn = document.getElementById('btn-stop');
    const badge = document.getElementById('sim-status-badge');

    if (state.simRunning) {
        startBtn.classList.add('running');
        startBtn.textContent = '▶';
        stopBtn.disabled = false;
        badge.className = 'status-badge running';
        badge.textContent = 'RUNNING';
    } else {
        startBtn.classList.remove('running');
        stopBtn.disabled = true;
        badge.className = 'status-badge offline';
        badge.textContent = 'OFFLINE';
    }
}

// =====================================================================
// WEBSOCKET — TELEMETRY STREAM
// =====================================================================
function connectWebSocket() {
    const wsUrl = `ws://${window.location.host}/ws/telemetry`;
    state.ws = new WebSocket(wsUrl);

    state.ws.onopen = () => {
        console.log('WebSocket connected');
    };

    state.ws.onmessage = (event) => {
        try {
            const snapshot = JSON.parse(event.data);
            state.telemetry = snapshot.telemetry || {};

            // Update sim status
            const sim = snapshot.simulation || {};
            state.simRunning = sim.running;
            updateSimUI();

            // Update elapsed time
            if (sim.elapsed_s) {
                document.getElementById('sim-elapsed').textContent = formatTime(sim.elapsed_s);
            }

            // Push data to charts
            pushChartData(snapshot);

            // Update scenario progress
            if (snapshot.scenario) {
                updateScenarioFromWS(snapshot.scenario);
            }

        } catch (e) { /* ignore parse errors */ }
    };

    state.ws.onclose = () => {
        console.log('WebSocket disconnected, reconnecting in 3s...');
        setTimeout(connectWebSocket, 3000);
    };

    state.ws.onerror = () => {
        state.ws.close();
    };
}

function pushChartData(snapshot) {
    const t = snapshot.telemetry || {};

    // Extract values from telemetry topics
    const battData = t['battery/status']?.data || {};
    const motorData = t['motor/telemetry']?.data || {};
    const ipcData = t['ipc/display']?.data || {};
    const vcuData = t['vehicle/state']?.data || {};

    const speed = ipcData.speed_kmh ?? vcuData.speed_kmh ?? motorData.speed_kmh ?? 0;
    const soc = battData.soc ?? 0;
    const motorTemp = motorData.motor_temp ?? motorData.temperature ?? 0;
    const power = motorData.power_w ?? ipcData.power_watts ?? 0;

    pushToRing(state.charts.speed, speed);
    pushToRing(state.charts.soc, soc);
    pushToRing(state.charts.motorTemp, motorTemp);
    pushToRing(state.charts.power, power);
}

function pushToRing(arr, value) {
    arr.push(value);
    if (arr.length > state.chartMaxPoints) arr.shift();
}

function formatTime(seconds) {
    const h = String(Math.floor(seconds / 3600)).padStart(2, '0');
    const m = String(Math.floor((seconds % 3600) / 60)).padStart(2, '0');
    const s = String(Math.floor(seconds % 60)).padStart(2, '0');
    return `${h}:${m}:${s}`;
}

// =====================================================================
// TELEMETRY PANEL
// =====================================================================
function setupTelemetryPanel() {
    document.getElementById('telemetry-header').addEventListener('click', () => {
        const panel = document.getElementById('telemetry-panel');
        panel.classList.toggle('collapsed');
        // Adjust main layout
        const collapsed = panel.classList.contains('collapsed');
        document.querySelector('.main-layout').style.bottom = collapsed ? '36px' : 'var(--telemetry-height)';
    });
}

// =====================================================================
// TELEMETRY CHART RENDERING
// =====================================================================
function drawMiniChart(canvasId, data, color, maxVal) {
    const canvas = document.getElementById(canvasId);
    if (!canvas) return;
    const ctx = canvas.getContext('2d');
    const w = canvas.parentElement.clientWidth - 20;
    const h = 80;
    canvas.width = w;
    canvas.height = h;

    ctx.clearRect(0, 0, w, h);

    if (data.length < 2) return;

    // Grid lines
    ctx.strokeStyle = 'rgba(255,255,255,.04)';
    ctx.lineWidth = 1;
    for (let i = 0; i < 4; i++) {
        const y = (h / 4) * i;
        ctx.beginPath();
        ctx.moveTo(0, y);
        ctx.lineTo(w, y);
        ctx.stroke();
    }

    // Draw line
    ctx.beginPath();
    ctx.strokeStyle = color;
    ctx.lineWidth = 2;
    ctx.lineJoin = 'round';

    const step = w / (state.chartMaxPoints - 1);
    const autoMax = maxVal || Math.max(...data, 1);

    data.forEach((val, i) => {
        const x = i * step;
        const y = h - (val / autoMax) * (h - 10) - 5;
        if (i === 0) ctx.moveTo(x, y);
        else ctx.lineTo(x, y);
    });
    ctx.stroke();

    // Gradient fill
    ctx.lineTo((data.length - 1) * step, h);
    ctx.lineTo(0, h);
    ctx.closePath();
    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, color.replace(')', ', 0.15)').replace('rgb', 'rgba'));
    grad.addColorStop(1, 'transparent');
    ctx.fillStyle = grad;
    ctx.fill();

    // Current value label
    const lastVal = data[data.length - 1];
    ctx.font = '600 12px Inter';
    ctx.fillStyle = color;
    ctx.textAlign = 'right';
    ctx.fillText(typeof lastVal === 'number' ? lastVal.toFixed(1) : '0', w - 4, 14);
}

// =====================================================================
// BLOCK DIAGRAM RENDERER
// =====================================================================
const blocks = [
    { id: 'bms', label: 'Battery\n(BMS)', type: 'sensor', x: 0, y: 0, w: 140, h: 80 },
    { id: 'motor', label: 'Motor\nController', type: 'actuator', x: 0, y: 0, w: 140, h: 80 },
    { id: 'steering', label: 'Steering\n& Throttle', type: 'sensor', x: 0, y: 0, w: 140, h: 80 },
    { id: 'brake', label: 'Brake\nSystem', type: 'sensor', x: 0, y: 0, w: 140, h: 80 },
    { id: 'tyre', label: 'Tyre &\nWheel', type: 'sensor', x: 0, y: 0, w: 140, h: 80 },
    { id: 'suspension', label: 'Suspension\nMonitor', type: 'sensor', x: 0, y: 0, w: 140, h: 80 },
    { id: 'vcu', label: 'VCU\n(Brain)', type: 'brain', x: 0, y: 0, w: 160, h: 100 },
    { id: 'ipc', label: 'Dashboard\n(IPC)', type: 'io', x: 0, y: 0, w: 140, h: 80 },
    { id: 'telemetry', label: 'Telemetry\nLogger', type: 'io', x: 0, y: 0, w: 140, h: 80 },
];

const connections = [
    { from: 'bms', to: 'vcu', topic: 'battery/status' },
    { from: 'steering', to: 'vcu', topic: 'steering/input' },
    { from: 'brake', to: 'vcu', topic: 'brake/status' },
    { from: 'tyre', to: 'vcu', topic: 'tyre/status' },
    { from: 'suspension', to: 'vcu', topic: 'suspension/status' },
    { from: 'vcu', to: 'motor', topic: 'motor/command' },
    { from: 'vcu', to: 'ipc', topic: 'ipc/display' },
    { from: 'vcu', to: 'telemetry', topic: 'vehicle/state' },
];

const TYPE_COLORS = {
    sensor: { header: '#2e7d32', bg: '#1a3a1e', border: '#4caf50' },
    actuator: { header: '#e65100', bg: '#3a2010', border: '#ff9800' },
    brain: { header: '#1565c0', bg: '#0d2040', border: '#42a5f5' },
    io: { header: '#6a1b9a', bg: '#2a1040', border: '#ab47bc' },
};

let animOffset = 0;

function layoutBlocks(canvasW, canvasH) {
    // Layout: sensors left, VCU center, outputs right
    const cx = canvasW / 2;
    const cy = canvasH / 2;

    // Left column: sensors
    const sensors = ['bms', 'steering', 'brake', 'tyre', 'suspension'];
    const leftX = cx - 300;
    const startY = cy - 200;
    sensors.forEach((id, i) => {
        const b = blocks.find(b => b.id === id);
        b.x = leftX - b.w / 2;
        b.y = startY + i * 95;
    });

    // Center: VCU
    const vcu = blocks.find(b => b.id === 'vcu');
    vcu.x = cx - vcu.w / 2;
    vcu.y = cy - vcu.h / 2;

    // Right column: outputs
    const rightX = cx + 300;
    const outputs = ['motor', 'ipc', 'telemetry'];
    const outStartY = cy - 120;
    outputs.forEach((id, i) => {
        const b = blocks.find(b => b.id === id);
        b.x = rightX - b.w / 2;
        b.y = outStartY + i * 110;
    });
}

function initBlockDiagram() {
    const canvas = document.getElementById('block-canvas');
    if (!canvas) return;
    resizeBlockCanvas();
    window.addEventListener('resize', resizeBlockCanvas);
}

function resizeBlockCanvas() {
    const canvas = document.getElementById('block-canvas');
    if (!canvas) return;
    const wrapper = canvas.parentElement;
    canvas.width = wrapper.clientWidth;
    canvas.height = wrapper.clientHeight;
    layoutBlocks(canvas.width, canvas.height);
}

function drawBlockDiagram() {
    const canvas = document.getElementById('block-canvas');
    if (!canvas || state.currentPage !== 'simulation') return;

    const ctx = canvas.getContext('2d');
    const w = canvas.width;
    const h = canvas.height;
    ctx.clearRect(0, 0, w, h);

    // Draw grid
    drawGrid(ctx, w, h);

    // Draw connections
    animOffset += 0.5;
    connections.forEach(conn => drawConnection(ctx, conn));

    // Draw blocks
    blocks.forEach(block => drawBlock(ctx, block));
}

function drawGrid(ctx, w, h) {
    ctx.strokeStyle = 'rgba(255,255,255,.02)';
    ctx.lineWidth = 1;
    const gridSize = 30;
    for (let x = 0; x < w; x += gridSize) {
        ctx.beginPath(); ctx.moveTo(x, 0); ctx.lineTo(x, h); ctx.stroke();
    }
    for (let y = 0; y < h; y += gridSize) {
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
    }
}

function drawBlock(ctx, block) {
    const colors = TYPE_COLORS[block.type];
    const { x, y, w, h } = block;
    const r = 8;

    // Shadow
    ctx.shadowColor = 'rgba(0,0,0,.4)';
    ctx.shadowBlur = 12;
    ctx.shadowOffsetY = 4;

    // Body
    ctx.fillStyle = colors.bg;
    ctx.strokeStyle = colors.border;
    ctx.lineWidth = 1.5;
    roundRect(ctx, x, y, w, h, r);
    ctx.fill();
    ctx.stroke();

    ctx.shadowColor = 'transparent';

    // Header bar
    ctx.fillStyle = colors.header;
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + w - r, y);
    ctx.arcTo(x + w, y, x + w, y + r, r);
    ctx.lineTo(x + w, y + 24);
    ctx.lineTo(x, y + 24);
    ctx.lineTo(x, y + r);
    ctx.arcTo(x, y, x + r, y, r);
    ctx.closePath();
    ctx.fill();

    // Label
    ctx.fillStyle = '#fff';
    ctx.font = '600 12px Inter';
    ctx.textAlign = 'center';
    const lines = block.label.split('\n');
    lines.forEach((line, i) => {
        const yOff = i === 0 ? y + 16 : y + 24 + 14 + (i - 1) * 16;
        if (i === 0) {
            // Header label
            ctx.font = '700 12px Inter';
            ctx.fillText(line, x + w / 2, yOff);
        } else {
            ctx.font = '400 11px Inter';
            ctx.fillStyle = 'rgba(255,255,255,.6)';
            ctx.fillText(line, x + w / 2, yOff);
        }
    });

    // Status dot
    const hasData = hasTopicData(block.id);
    const dotColor = hasData ? '#00e676' : 'rgba(255,255,255,.2)';
    ctx.beginPath();
    ctx.arc(x + w - 12, y + 12, 4, 0, Math.PI * 2);
    ctx.fillStyle = dotColor;
    ctx.fill();
    if (hasData) {
        ctx.shadowColor = '#00e676';
        ctx.shadowBlur = 8;
        ctx.fill();
        ctx.shadowColor = 'transparent';
    }

    // Port dots
    // Input port (left side)
    ctx.fillStyle = '#448aff';
    ctx.beginPath();
    ctx.arc(x, y + h / 2, 5, 0, Math.PI * 2);
    ctx.fill();

    // Output port (right side)
    ctx.fillStyle = '#ff9800';
    ctx.beginPath();
    ctx.arc(x + w, y + h / 2, 5, 0, Math.PI * 2);
    ctx.fill();
}

function drawConnection(ctx, conn) {
    const fromBlock = blocks.find(b => b.id === conn.from);
    const toBlock = blocks.find(b => b.id === conn.to);
    if (!fromBlock || !toBlock) return;

    const x1 = fromBlock.x + fromBlock.w;
    const y1 = fromBlock.y + fromBlock.h / 2;
    const x2 = toBlock.x;
    const y2 = toBlock.y + toBlock.h / 2;

    // Control points for smooth curve
    const cpx = (x1 + x2) / 2;

    const hasData = !!state.telemetry[conn.topic];

    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.bezierCurveTo(cpx, y1, cpx, y2, x2, y2);

    ctx.strokeStyle = hasData ? 'rgba(0,212,255,.6)' : 'rgba(255,255,255,.1)';
    ctx.lineWidth = hasData ? 2.5 : 1.5;

    if (hasData) {
        ctx.setLineDash([8, 6]);
        ctx.lineDashOffset = -animOffset;
    } else {
        ctx.setLineDash([]);
    }
    ctx.stroke();
    ctx.setLineDash([]);

    // Data label on connection
    if (hasData) {
        const mx = (x1 + x2) / 2;
        const my = (y1 + y2) / 2 - 10;
        const val = getTopicLabel(conn.topic);

        ctx.font = '500 10px JetBrains Mono';
        ctx.fillStyle = 'rgba(0,212,255,.8)';
        ctx.textAlign = 'center';
        ctx.fillText(val, mx, my);
    }
}

function hasTopicData(blockId) {
    const topicsForBlock = {
        bms: 'battery/status', motor: 'motor/telemetry', steering: 'steering/input',
        brake: 'brake/status', tyre: 'tyre/status', suspension: 'suspension/status',
        vcu: 'vehicle/state', ipc: 'ipc/display', telemetry: 'vehicle/state',
    };
    return !!state.telemetry[topicsForBlock[blockId]];
}

function getTopicLabel(topic) {
    const data = state.telemetry[topic]?.data;
    if (!data) return '';

    switch (topic) {
        case 'battery/status': return `SOC: ${(data.soc ?? 0).toFixed(0)}%`;
        case 'motor/telemetry': return `RPM: ${(data.rpm ?? 0).toFixed(0)}`;
        case 'steering/input': return `Thr: ${(data.throttle_pct ?? 0).toFixed(0)}%`;
        case 'brake/status': return `Brk: ${(data.pressure_front ?? data.brake_left_pct ?? 0).toFixed(0)}`;
        case 'tyre/status': return `PSI: ${(data.front_pressure ?? 0).toFixed(0)}`;
        case 'suspension/status': return `F: ${(data.front_travel_mm ?? 0).toFixed(0)}mm`;
        case 'motor/command': return `Trq: ${(data.torque_nm ?? 0).toFixed(1)}Nm`;
        case 'ipc/display': return `IPC ✓`;
        case 'vehicle/state': return data.state || 'OFF';
        default: return '';
    }
}

function roundRect(ctx, x, y, w, h, r) {
    ctx.beginPath();
    ctx.moveTo(x + r, y);
    ctx.lineTo(x + w - r, y);
    ctx.arcTo(x + w, y, x + w, y + r, r);
    ctx.lineTo(x + w, y + h - r);
    ctx.arcTo(x + w, y + h, x + w - r, y + h, r);
    ctx.lineTo(x + r, y + h);
    ctx.arcTo(x, y + h, x, y + h - r, r);
    ctx.lineTo(x, y + r);
    ctx.arcTo(x, y, x + r, y, r);
    ctx.closePath();
}

// =====================================================================
// SCENARIO BUILDER
// =====================================================================

const scenarioState = {
    profiles: [],          // Available profile catalog
    timeline: [],          // Array of {type, label, duration_s, params, id}
    nextId: 1,             // Unique IDs for timeline blocks
    activeBlockIdx: -1,    // Currently executing block index
    loaded: false,         // Whether scenario is loaded on the server
    editingBlockId: null,  // Block with open parameter editor
};

async function initScenarioBuilder() {
    console.log('[ScenarioBuilder] Initializing...');
    // Fetch profile catalog
    try {
        const res = await fetch('/api/sim/profiles');
        console.log('[ScenarioBuilder] Fetch response status:', res.status);
        const data = await res.json();
        console.log('[ScenarioBuilder] Got profiles:', data.profiles?.length || 0);
        scenarioState.profiles = data.profiles || [];
    } catch (e) {
        console.error('[ScenarioBuilder] Failed to load profiles:', e);
        return;
    }

    console.log('[ScenarioBuilder] Rendering palette with', scenarioState.profiles.length, 'profiles');
    renderPalette();
    setupTimelineDrop();
    setupScenarioControls();
    console.log('[ScenarioBuilder] Init complete');
}

function renderPalette() {
    const palette = document.getElementById('scenario-palette');
    if (!palette) return;

    palette.innerHTML = '';
    scenarioState.profiles.forEach(profile => {
        const card = document.createElement('div');
        card.className = 'palette-card';
        card.draggable = true;
        card.dataset.profileType = profile.type;
        card.innerHTML = `
            <div class="palette-icon">${profile.icon}</div>
            <div class="palette-info">
                <div class="palette-label">${profile.label}</div>
                <div class="palette-desc">${profile.description}</div>
            </div>
        `;

        card.addEventListener('dragstart', (e) => {
            e.dataTransfer.setData('application/profile-type', profile.type);
            e.dataTransfer.effectAllowed = 'copy';
            card.classList.add('dragging');
        });
        card.addEventListener('dragend', () => card.classList.remove('dragging'));

        palette.appendChild(card);
    });
}

function setupTimelineDrop() {
    const timeline = document.getElementById('scenario-timeline');
    if (!timeline) return;

    timeline.addEventListener('dragover', (e) => {
        e.preventDefault();
        e.dataTransfer.dropEffect = 'copy';
        timeline.classList.add('drag-over');

        // Find insertion point
        const afterElement = getDragAfterElement(timeline, e.clientX);
        const indicator = timeline.querySelector('.drop-indicator');
        if (indicator) indicator.remove();

        const mark = document.createElement('div');
        mark.className = 'drop-indicator';
        if (afterElement) {
            timeline.insertBefore(mark, afterElement);
        } else {
            timeline.appendChild(mark);
        }
    });

    timeline.addEventListener('dragleave', (e) => {
        if (!timeline.contains(e.relatedTarget)) {
            timeline.classList.remove('drag-over');
            timeline.querySelector('.drop-indicator')?.remove();
        }
    });

    timeline.addEventListener('drop', (e) => {
        e.preventDefault();
        timeline.classList.remove('drag-over');
        timeline.querySelector('.drop-indicator')?.remove();

        const profileType = e.dataTransfer.getData('application/profile-type');
        const blockId = e.dataTransfer.getData('application/block-id');

        if (profileType) {
            // New block from palette
            const profile = scenarioState.profiles.find(p => p.type === profileType);
            if (!profile) return;

            const block = {
                type: profile.type,
                label: profile.label,
                duration_s: profile.default_duration_s,
                params: { ...profile.default_params },
                id: scenarioState.nextId++,
            };

            const afterElement = getDragAfterElement(timeline, e.clientX);
            const afterIdx = afterElement
                ? scenarioState.timeline.findIndex(b => b.id === parseInt(afterElement.dataset.blockId))
                : scenarioState.timeline.length;

            scenarioState.timeline.splice(afterIdx, 0, block);
        } else if (blockId) {
            // Reorder existing block
            const id = parseInt(blockId);
            const oldIdx = scenarioState.timeline.findIndex(b => b.id === id);
            if (oldIdx < 0) return;

            const [moved] = scenarioState.timeline.splice(oldIdx, 1);
            const afterElement = getDragAfterElement(timeline, e.clientX);
            const newIdx = afterElement
                ? scenarioState.timeline.findIndex(b => b.id === parseInt(afterElement.dataset.blockId))
                : scenarioState.timeline.length;

            scenarioState.timeline.splice(newIdx, 0, moved);
        }

        renderTimeline();
        drawScenarioPreview();
    });
}

function getDragAfterElement(container, x) {
    const elements = [...container.querySelectorAll('.timeline-block:not(.dragging)')];
    let closest = null;
    let closestOffset = Infinity;

    elements.forEach(el => {
        const box = el.getBoundingClientRect();
        const offset = x - box.left - box.width / 2;
        if (offset < 0 && offset > -closestOffset) {
            closestOffset = -offset;
            closest = el;
        }
    });

    return closest;
}

function renderTimeline() {
    const timeline = document.getElementById('scenario-timeline');
    const emptyMsg = document.getElementById('timeline-empty');
    const loadBtn = document.getElementById('scenario-load-btn');
    const clearBtn = document.getElementById('scenario-clear-btn');
    const exportBtn = document.getElementById('scenario-export-btn');

    if (!timeline) return;

    // Remove ALL dynamic children (blocks, connectors, AND editors)
    timeline.querySelectorAll('.timeline-block, .timeline-connector, .tblock-editor, .drop-indicator').forEach(el => el.remove());

    if (scenarioState.timeline.length === 0) {
        if (emptyMsg) emptyMsg.style.display = 'block';
        if (loadBtn) loadBtn.disabled = true;
        if (clearBtn) clearBtn.disabled = true;
        if (exportBtn) exportBtn.disabled = true;
        document.getElementById('timeline-duration').textContent = '0.0s';
        hideEditorPanel();
        return;
    }

    if (emptyMsg) emptyMsg.style.display = 'none';
    if (loadBtn) loadBtn.disabled = false;
    if (clearBtn) clearBtn.disabled = false;
    if (exportBtn) exportBtn.disabled = false;

    // Compute total duration
    const totalDuration = scenarioState.timeline.reduce((sum, b) => sum + b.duration_s, 0);
    document.getElementById('timeline-duration').textContent = `${totalDuration.toFixed(1)}s`;

    scenarioState.timeline.forEach((block, idx) => {
        // Connector line between blocks
        if (idx > 0) {
            const conn = document.createElement('div');
            conn.className = 'timeline-connector';
            timeline.appendChild(conn);
        }

        const profile = scenarioState.profiles.find(p => p.type === block.type);
        const isActive = scenarioState.activeBlockIdx === idx;
        const isSelected = scenarioState.editingBlockId === block.id;

        const el = document.createElement('div');
        el.className = `timeline-block${isActive ? ' active' : ''}${isSelected ? ' selected' : ''}`;
        el.draggable = true;
        el.dataset.blockId = block.id;
        el.innerHTML = `
            <div class="tblock-header">
                <span class="tblock-icon">${profile?.icon || '?'}</span>
                <span class="tblock-label">${block.label}</span>
                <button class="tblock-remove" data-id="${block.id}">✕</button>
            </div>
            <div class="tblock-meta">
                <span class="tblock-duration">${block.duration_s.toFixed(1)}s</span>
            </div>
        `;

        // Click to select and show editor panel below timeline
        el.addEventListener('click', (e) => {
            if (e.target.classList.contains('tblock-remove')) return;
            toggleBlockEditor(block.id);
        });

        // Remove button
        el.querySelector('.tblock-remove').addEventListener('click', (e) => {
            e.stopPropagation();
            if (scenarioState.editingBlockId === block.id) {
                scenarioState.editingBlockId = null;
            }
            scenarioState.timeline = scenarioState.timeline.filter(b => b.id !== block.id);
            renderTimeline();
            drawScenarioPreview();
        });

        // Drag to reorder
        el.addEventListener('dragstart', (e) => {
            e.dataTransfer.setData('application/block-id', String(block.id));
            e.dataTransfer.effectAllowed = 'move';
            el.classList.add('dragging');
        });
        el.addEventListener('dragend', () => el.classList.remove('dragging'));

        timeline.appendChild(el);
    });

    // If a block is selected, render its editor in the separate panel
    if (scenarioState.editingBlockId !== null) {
        const block = scenarioState.timeline.find(b => b.id === scenarioState.editingBlockId);
        if (block) {
            const profile = scenarioState.profiles.find(p => p.type === block.type);
            if (profile) showEditorPanel(block, profile);
        }
    }
}

function toggleBlockEditor(blockId) {
    if (scenarioState.editingBlockId === blockId) {
        scenarioState.editingBlockId = null;
        hideEditorPanel();
    } else {
        scenarioState.editingBlockId = blockId;
    }
    renderTimeline();
}

function hideEditorPanel() {
    const panel = document.getElementById('block-editor-panel');
    if (panel) {
        panel.classList.add('hidden');
        panel.innerHTML = '';
    }
}

function showEditorPanel(block, profile) {
    const panel = document.getElementById('block-editor-panel');
    if (!panel) return;

    panel.classList.remove('hidden');

    // Header with close button
    let html = `
        <div class="editor-panel-header">
            <span>${profile.icon} ${block.label} — Settings</span>
            <button class="editor-close-btn" id="editor-close-btn">✕</button>
        </div>
        <div class="editor-panel-body">
            <div class="editor-row">
                <label>Duration (s)</label>
                <input type="range" min="1" max="120" step="0.5" value="${block.duration_s}"
                       class="editor-slider" data-key="__duration__" data-block-id="${block.id}">
                <span class="editor-value">${block.duration_s.toFixed(1)}s</span>
            </div>
    `;

    // Parameter-specific controls
    (profile.param_schema || []).forEach(param => {
        const val = block.params[param.key] ?? param.default;

        if (param.options) {
            html += `
                <div class="editor-row">
                    <label>${param.label}</label>
                    <select class="editor-select" data-key="${param.key}" data-block-id="${block.id}">
                        ${param.options.map(opt =>
                `<option value="${opt}" ${opt === val ? 'selected' : ''}>${opt}</option>`
            ).join('')}
                    </select>
                </div>
            `;
        } else {
            html += `
                <div class="editor-row">
                    <label>${param.label}</label>
                    <input type="range" min="${param.min}" max="${param.max}" step="${param.step}"
                           value="${val}" class="editor-slider" data-key="${param.key}" data-block-id="${block.id}">
                    <span class="editor-value">${typeof val === 'number' ? val.toFixed(1) : val}</span>
                </div>
            `;
        }
    });

    html += '</div>';
    panel.innerHTML = html;

    // Close button
    document.getElementById('editor-close-btn')?.addEventListener('click', () => {
        scenarioState.editingBlockId = null;
        hideEditorPanel();
        renderTimeline();
    });

    // Slider listeners
    panel.querySelectorAll('.editor-slider').forEach(slider => {
        slider.addEventListener('input', (e) => {
            const blockId = parseInt(e.target.dataset.blockId);
            const key = e.target.dataset.key;
            const value = parseFloat(e.target.value);
            const block = scenarioState.timeline.find(b => b.id === blockId);
            if (!block) return;

            if (key === '__duration__') {
                block.duration_s = value;
            } else {
                block.params[key] = value;
            }

            e.target.nextElementSibling.textContent = key === '__duration__'
                ? `${value.toFixed(1)}s` : value.toFixed(1);
            drawScenarioPreview();

            // Update total duration display
            const total = scenarioState.timeline.reduce((s, b) => s + b.duration_s, 0);
            document.getElementById('timeline-duration').textContent = `${total.toFixed(1)}s`;

            // Update the card duration badge
            const cardEl = document.querySelector(`.timeline-block[data-block-id="${blockId}"] .tblock-duration`);
            if (cardEl) cardEl.textContent = `${block.duration_s.toFixed(1)}s`;
        });
    });

    panel.querySelectorAll('.editor-select').forEach(select => {
        select.addEventListener('change', (e) => {
            const blockId = parseInt(e.target.dataset.blockId);
            const key = e.target.dataset.key;
            const block = scenarioState.timeline.find(b => b.id === blockId);
            if (!block) return;
            block.params[key] = e.target.value;
            drawScenarioPreview();
        });
    });
}

function createParamEditor(block, profile) {
    const editor = document.createElement('div');
    editor.className = 'tblock-editor';

    // Duration slider (always present)
    let html = `
        <div class="editor-row">
            <label>Duration (s)</label>
            <input type="range" min="1" max="120" step="0.5" value="${block.duration_s}"
                   class="editor-slider" data-key="__duration__" data-block-id="${block.id}">
            <span class="editor-value">${block.duration_s.toFixed(1)}s</span>
        </div>
    `;

    // Parameter-specific controls
    (profile.param_schema || []).forEach(param => {
        const val = block.params[param.key] ?? param.default;

        if (param.options) {
            // Select dropdown
            html += `
                <div class="editor-row">
                    <label>${param.label}</label>
                    <select class="editor-select" data-key="${param.key}" data-block-id="${block.id}">
                        ${param.options.map(opt =>
                `<option value="${opt}" ${opt === val ? 'selected' : ''}>${opt}</option>`
            ).join('')}
                    </select>
                </div>
            `;
        } else {
            // Slider
            html += `
                <div class="editor-row">
                    <label>${param.label}</label>
                    <input type="range" min="${param.min}" max="${param.max}" step="${param.step}"
                           value="${val}" class="editor-slider" data-key="${param.key}" data-block-id="${block.id}">
                    <span class="editor-value">${typeof val === 'number' ? val.toFixed(1) : val}</span>
                </div>
            `;
        }
    });

    editor.innerHTML = html;

    // Attach input event listeners
    editor.querySelectorAll('.editor-slider').forEach(slider => {
        slider.addEventListener('input', (e) => {
            const blockId = parseInt(e.target.dataset.blockId);
            const key = e.target.dataset.key;
            const value = parseFloat(e.target.value);
            const block = scenarioState.timeline.find(b => b.id === blockId);
            if (!block) return;

            if (key === '__duration__') {
                block.duration_s = value;
            } else {
                block.params[key] = value;
            }

            e.target.nextElementSibling.textContent = key === '__duration__'
                ? `${value.toFixed(1)}s` : value.toFixed(1);
            drawScenarioPreview();

            // Update total duration display
            const total = scenarioState.timeline.reduce((s, b) => s + b.duration_s, 0);
            document.getElementById('timeline-duration').textContent = `${total.toFixed(1)}s`;
        });
    });

    editor.querySelectorAll('.editor-select').forEach(select => {
        select.addEventListener('change', (e) => {
            const blockId = parseInt(e.target.dataset.blockId);
            const key = e.target.dataset.key;
            const block = scenarioState.timeline.find(b => b.id === blockId);
            if (!block) return;
            block.params[key] = e.target.value;
            drawScenarioPreview();
        });
    });

    return editor;
}

function drawScenarioPreview() {
    const canvas = document.getElementById('scenario-preview-canvas');
    if (!canvas || scenarioState.timeline.length === 0) {
        if (canvas) {
            const ctx = canvas.getContext('2d');
            ctx.clearRect(0, 0, canvas.width, canvas.height);
        }
        return;
    }

    const ctx = canvas.getContext('2d');
    const wrapper = canvas.parentElement;
    const w = wrapper.clientWidth - 2;
    const h = 100;
    canvas.width = w;
    canvas.height = h;

    ctx.clearRect(0, 0, w, h);

    // Background
    ctx.fillStyle = 'rgba(10, 12, 18, 0.6)';
    ctx.fillRect(0, 0, w, h);

    // Grid
    ctx.strokeStyle = 'rgba(255,255,255,.05)';
    ctx.lineWidth = 1;
    for (let i = 0; i < 5; i++) {
        const y = (h / 4) * i;
        ctx.beginPath(); ctx.moveTo(0, y); ctx.lineTo(w, y); ctx.stroke();
    }

    // Compute total duration
    const totalDuration = scenarioState.timeline.reduce((s, b) => s + b.duration_s, 0);
    if (totalDuration <= 0) return;

    // Sample at 1/2 second intervals
    const samples = Math.ceil(totalDuration * 2);
    const throttleData = [];
    const brakeData = [];

    // Calculate block boundaries for background shading
    let cumTime = 0;
    const blockBounds = scenarioState.timeline.map(b => {
        const start = cumTime;
        cumTime += b.duration_s;
        return { start, end: cumTime };
    });

    // Shade block boundaries
    blockBounds.forEach((bounds, idx) => {
        const x1 = (bounds.start / totalDuration) * w;
        const x2 = (bounds.end / totalDuration) * w;
        ctx.fillStyle = idx % 2 === 0 ? 'rgba(255,255,255,.02)' : 'rgba(255,255,255,.04)';
        ctx.fillRect(x1, 0, x2 - x1, h);

        // Active block highlight
        if (scenarioState.activeBlockIdx === idx) {
            ctx.fillStyle = 'rgba(0, 212, 255, 0.08)';
            ctx.fillRect(x1, 0, x2 - x1, h);
            ctx.strokeStyle = 'rgba(0, 212, 255, 0.4)';
            ctx.lineWidth = 2;
            ctx.strokeRect(x1, 0, x2 - x1, h);
        }
    });

    // Evaluate profiles to build preview data
    for (let i = 0; i <= samples; i++) {
        const t = (i / samples) * totalDuration;

        // Find which block we're in
        let localT = t;
        let found = false;
        for (const block of scenarioState.timeline) {
            if (localT < block.duration_s) {
                // Simplified evaluation for preview
                const result = evaluateProfilePreview(block, localT);
                throttleData.push(result.throttle);
                brakeData.push(result.brake);
                found = true;
                break;
            }
            localT -= block.duration_s;
        }
        if (!found) {
            throttleData.push(0);
            brakeData.push(0);
        }
    }

    // Draw brake line (red)
    drawPreviewLine(ctx, brakeData, w, h, 'rgb(255, 82, 82)', 100);

    // Draw throttle line (cyan)
    drawPreviewLine(ctx, throttleData, w, h, 'rgb(0, 212, 255)', 100);

    // Labels
    ctx.font = '600 10px Inter';
    ctx.fillStyle = 'rgb(0, 212, 255)';
    ctx.textAlign = 'left';
    ctx.fillText('Throttle', 6, 12);
    ctx.fillStyle = 'rgb(255, 82, 82)';
    ctx.fillText('Brake', 6, 24);
}

function drawPreviewLine(ctx, data, w, h, color, maxVal) {
    if (data.length < 2) return;

    ctx.beginPath();
    ctx.strokeStyle = color;
    ctx.lineWidth = 1.5;
    ctx.lineJoin = 'round';

    const step = w / (data.length - 1);
    data.forEach((val, i) => {
        const x = i * step;
        const y = h - (val / maxVal) * (h - 10) - 5;
        if (i === 0) ctx.moveTo(x, y); else ctx.lineTo(x, y);
    });
    ctx.stroke();

    // Gradient fill
    ctx.lineTo((data.length - 1) * step, h);
    ctx.lineTo(0, h);
    ctx.closePath();
    const grad = ctx.createLinearGradient(0, 0, 0, h);
    grad.addColorStop(0, color.replace(')', ', 0.12)').replace('rgb', 'rgba'));
    grad.addColorStop(1, 'transparent');
    ctx.fillStyle = grad;
    ctx.fill();
}

function evaluateProfilePreview(block, t) {
    // Simplified local evaluation for preview chart (mirrors Python logic)
    const p = block.params;

    switch (block.type) {
        case 'throttle_ramp': {
            const target = p.target_pct || 80;
            const ramp = p.ramp_time_s || block.duration_s;
            const throttle = ramp <= 0 ? target : Math.min(t / ramp, 1) * target;
            return { throttle: Math.max(0, Math.min(100, throttle)), brake: 0 };
        }
        case 'constant_speed': {
            const target = p.target_kmh || 25;
            const throttle = (target / 35) * 100;
            return { throttle: Math.max(0, Math.min(100, throttle)), brake: 0 };
        }
        case 'coast':
            return { throttle: 0, brake: 0 };
        case 'brake': {
            const intensity = p.intensity_pct || 50;
            const ramp = p.ramp_s || 1;
            const factor = ramp <= 0 ? 1 : Math.min(t / ramp, 1);
            return { throttle: 0, brake: intensity * factor };
        }
        case 'drive_cycle': {
            // Use simplified lookup
            return evaluateDriveCyclePreview(p.cycle_name || 'urban', t, block.duration_s);
        }
        default:
            return { throttle: 0, brake: 0 };
    }
}

// Simplified drive cycle data for preview
const DRIVE_CYCLE_PREVIEW = {
    urban: [
        [0, 0, 0], [3, 40, 0], [6, 60, 0], [10, 60, 0], [15, 0, 0], [18, 0, 40], [20, 0, 0],
        [25, 0, 0], [28, 50, 0], [32, 70, 0], [38, 70, 0], [42, 0, 0], [44, 0, 30], [46, 0, 0],
        [48, 40, 0], [52, 50, 0], [56, 0, 0], [58, 0, 50], [60, 0, 0],
    ],
    highway: [
        [0, 0, 0], [5, 60, 0], [10, 80, 0], [15, 90, 0], [40, 90, 0], [42, 0, 0],
        [45, 0, 30], [48, 70, 0], [55, 70, 0], [57, 0, 0], [59, 0, 40], [60, 0, 0],
    ],
    mixed: [
        [0, 0, 0], [2, 30, 0], [5, 50, 0], [8, 0, 0], [10, 0, 20], [12, 60, 0],
        [18, 80, 0], [25, 80, 0], [28, 0, 0], [30, 0, 60], [32, 0, 0], [35, 40, 0],
        [38, 50, 0], [42, 0, 0], [44, 0, 30], [46, 30, 0], [48, 60, 0], [52, 70, 0],
        [56, 0, 0], [58, 0, 45], [60, 0, 0],
    ],
};

function evaluateDriveCyclePreview(cycleName, t, duration) {
    const points = DRIVE_CYCLE_PREVIEW[cycleName] || DRIVE_CYCLE_PREVIEW.urban;
    for (let i = 0; i < points.length - 1; i++) {
        const [t0, thr0, brk0] = points[i];
        const [t1, thr1, brk1] = points[i + 1];
        if (t0 <= t && t < t1) {
            const frac = (t - t0) / (t1 - t0);
            return {
                throttle: thr0 + frac * (thr1 - thr0),
                brake: brk0 + frac * (brk1 - brk0),
            };
        }
    }
    const last = points[points.length - 1];
    return { throttle: last[1], brake: last[2] };
}

function setupScenarioControls() {
    // Load scenario
    document.getElementById('scenario-load-btn')?.addEventListener('click', async () => {
        if (scenarioState.timeline.length === 0) return;

        const blocks = scenarioState.timeline.map(b => ({
            type: b.type,
            duration_s: b.duration_s,
            label: b.label,
            params: b.params,
        }));

        try {
            const res = await fetch('/api/sim/scenario', {
                method: 'POST',
                headers: { 'Content-Type': 'application/json' },
                body: JSON.stringify({ blocks }),
            });
            const data = await res.json();
            scenarioState.loaded = true;
            updateScenarioBadge('loaded', `Loaded • ${data.total_duration_s?.toFixed(1)}s`);
            showToast(`Scenario loaded: ${data.blocks} blocks, ${data.total_duration_s?.toFixed(1)}s`);
        } catch (e) {
            showToast('Failed to load scenario!', 'error');
        }
    });

    // Clear scenario
    document.getElementById('scenario-clear-btn')?.addEventListener('click', async () => {
        try {
            await fetch('/api/sim/scenario', { method: 'DELETE' });
        } catch (e) { /* ignore network errors */ }

        scenarioState.timeline = [];
        scenarioState.loaded = false;
        scenarioState.activeBlockIdx = -1;
        scenarioState.editingBlockId = null;
        renderTimeline();
        drawScenarioPreview();
        updateScenarioBadge('idle', 'No Scenario');
        showToast('Scenario cleared');
    });

    // Export JSON
    document.getElementById('scenario-export-btn')?.addEventListener('click', () => {
        const blocks = scenarioState.timeline.map(b => ({
            type: b.type,
            duration_s: b.duration_s,
            label: b.label,
            params: b.params,
        }));
        const json = JSON.stringify({ blocks }, null, 2);
        navigator.clipboard.writeText(json).then(() => {
            showToast('Scenario JSON copied to clipboard ✓');
        }).catch(() => {
            showToast('Copy failed!', 'error');
        });
    });
}

function updateScenarioBadge(status, text) {
    const container = document.getElementById('scenario-status');
    if (!container) return;
    container.innerHTML = `<span class="scenario-badge ${status}">${text}</span>`;
}

function updateScenarioFromWS(scenarioData) {
    if (!scenarioData) return;

    if (scenarioData.active) {
        const idx = scenarioData.current_block_idx;
        if (idx !== scenarioState.activeBlockIdx) {
            scenarioState.activeBlockIdx = idx;
            renderTimeline();
            drawScenarioPreview();
        }
        const blockType = scenarioData.current_block_type || '';
        updateScenarioBadge('running', `▶ Block ${idx + 1}/${scenarioData.total_blocks} • ${blockType}`);
    } else if (scenarioData.loaded) {
        if (scenarioState.activeBlockIdx !== -1) {
            scenarioState.activeBlockIdx = -1;
            renderTimeline();
            drawScenarioPreview();
        }
        updateScenarioBadge('loaded', `Loaded • ${scenarioData.total_duration_s?.toFixed(1)}s`);
    }
}

// =====================================================================
// RENDER LOOP
// =====================================================================
function renderLoop() {
    drawBlockDiagram();

    // Update charts every 3rd frame
    if (Math.floor(performance.now() / 100) % 3 === 0) {
        drawMiniChart('chart-speed', state.charts.speed, 'rgb(0, 212, 255)', 35);
        drawMiniChart('chart-soc', state.charts.soc, 'rgb(0, 230, 118)', 100);
        drawMiniChart('chart-motor-temp', state.charts.motorTemp, 'rgb(255, 179, 0)', 120);
        drawMiniChart('chart-power', state.charts.power, 'rgb(179, 136, 255)', 400);
    }

    requestAnimationFrame(renderLoop);
}

// =====================================================================
// TOAST NOTIFICATIONS
// =====================================================================
function showToast(message, type = 'success') {
    const toast = document.createElement('div');
    toast.style.cssText = `
    position: fixed; bottom: 200px; right: 20px; z-index: 999;
    padding: 10px 20px; border-radius: 8px;
    font-size: 13px; font-weight: 500;
    background: ${type === 'success' ? 'rgba(0,230,118,.15)' : 'rgba(255,68,68,.15)'};
    color: ${type === 'success' ? '#00e676' : '#ff4444'};
    border: 1px solid ${type === 'success' ? 'rgba(0,230,118,.3)' : 'rgba(255,68,68,.3)'};
    animation: fade-in .2s ease;
  `;
    toast.textContent = message;
    document.body.appendChild(toast);
    setTimeout(() => toast.remove(), 2500);
}
