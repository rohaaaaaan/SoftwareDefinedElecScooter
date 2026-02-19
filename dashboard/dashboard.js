/**
 * SDES Dashboard — Real-time Telemetry Display
 * ============================================
 * Connects to the IPC WebSocket server and renders:
 *  - Animated speed gauge (canvas arc + needle)
 *  - Battery SOC gauge (canvas arc)
 *  - Live stats, alerts, tyre pressure, suspension bars
 *
 * All values animate smoothly between updates using lerp.
 */

// =============================================================================
// Configuration
// =============================================================================

const WS_PORT = 8765;
const WS_URL = `ws://${location.hostname || 'localhost'}:${WS_PORT}`;
const RECONNECT_DELAY = 2000;
const MAX_SPEED = 35; // km/h (max gauge value)
const DEMO_MODE = true; // Run demo if no WS connection

// =============================================================================
// State
// =============================================================================

const state = {
    speed: 0,
    targetSpeed: 0,
    soc: 85,
    targetSoc: 85,
    voltage: 36.0,
    current: 0.0,
    power: 0,
    motorTemp: 25,
    batteryTemp: 25,
    rangeKm: 0,
    tripKm: 0,
    odometerKm: 0,
    frontPsi: 48,
    rearPsi: 52,
    frontSpeedKmh: 0,
    rearSpeedKmh: 0,
    vehicleState: 'OFF',
    driveMode: 'NORMAL',
    brakeLight: 'OFF',
    warnings: [],
    dtcs: [],
    susFront: 3,
    susRear: 4,
    vibration: 0.0,
    connected: false,
    uptimeS: 0,
};

// =============================================================================
// DOM References
// =============================================================================

const $ = (sel) => document.querySelector(sel);
const speedCanvas = $('#speed-canvas');
const batteryCanvas = $('#battery-canvas');
const speedCtx = speedCanvas.getContext('2d');
const battCtx = batteryCanvas.getContext('2d');

// =============================================================================
// WebSocket Connection
// =============================================================================

let ws = null;
let reconnectTimer = null;

function connectWS() {
    ws = new WebSocket(WS_URL);

    ws.onopen = () => {
        state.connected = true;
        updateConnectionBanner(true);
        console.log('[SDES] WebSocket connected');
    };

    ws.onmessage = (event) => {
        try {
            const msg = JSON.parse(event.data);
            if (msg.type === 'telemetry' && msg.data) {
                applyTelemetry(msg.data);
            }
        } catch (e) {
            console.error('[SDES] Parse error:', e);
        }
    };

    ws.onclose = () => {
        state.connected = false;
        updateConnectionBanner(false);
        console.log('[SDES] WebSocket disconnected, reconnecting...');
        reconnectTimer = setTimeout(connectWS, RECONNECT_DELAY);
    };

    ws.onerror = () => {
        ws.close();
    };
}

function applyTelemetry(d) {
    state.targetSpeed = d.speed_kmh ?? state.targetSpeed;
    state.targetSoc = d.battery_soc ?? state.targetSoc;
    state.voltage = d.battery_voltage ?? state.voltage;
    state.current = d.battery_current ?? state.current;
    state.power = d.motor_power_w ?? state.power;
    state.motorTemp = d.motor_temp ?? state.motorTemp;
    state.batteryTemp = d.battery_temp ?? state.batteryTemp;
    state.rangeKm = d.range_km ?? state.rangeKm;
    state.tripKm = d.trip_km ?? state.tripKm;
    state.odometerKm = d.odometer_km ?? state.odometerKm;
    state.frontPsi = d.front_pressure ?? state.frontPsi;
    state.rearPsi = d.rear_pressure ?? state.rearPsi;
    state.vehicleState = d.vehicle_state ?? state.vehicleState;
    state.driveMode = d.drive_mode ?? state.driveMode;
    state.warnings = d.warnings ?? [];
    state.dtcs = d.active_dtcs ?? [];
    state.brakeLight = d.brake_light ?? 'OFF';

    // Tyre speeds (from tyre data if embedded)
    state.frontSpeedKmh = d.front_speed_kmh ?? state.frontSpeedKmh;
    state.rearSpeedKmh = d.rear_speed_kmh ?? state.rearSpeedKmh;

    // Suspension
    if (d.sus_front !== undefined) state.susFront = d.sus_front;
    if (d.sus_rear !== undefined) state.susRear = d.sus_rear;
    if (d.vibration_g !== undefined) state.vibration = d.vibration_g;

    state.uptimeS = d.uptime_seconds ?? state.uptimeS;
}

function updateConnectionBanner(connected) {
    const banner = $('#connection-banner');
    const text = $('#connection-text');
    if (connected) {
        banner.className = 'connection-banner connected';
        text.textContent = 'Connected to SDES';
    } else {
        banner.className = 'connection-banner disconnected';
        text.textContent = 'Connecting…';
    }
}

// =============================================================================
// Canvas Gauge Rendering
// =============================================================================

function drawSpeedGauge(ctx, w, h, speed) {
    ctx.clearRect(0, 0, w, h);
    const cx = w / 2, cy = h / 2;
    const r = Math.min(cx, cy) - 20;

    // Gauge arc range: 135° to 405° (270° sweep)
    const startAngle = (135 * Math.PI) / 180;
    const endAngle = (405 * Math.PI) / 180;
    const sweepAngle = endAngle - startAngle;

    // Background track
    ctx.beginPath();
    ctx.arc(cx, cy, r, startAngle, endAngle);
    ctx.strokeStyle = 'rgba(255,255,255,0.06)';
    ctx.lineWidth = 12;
    ctx.lineCap = 'round';
    ctx.stroke();

    // Value arc
    const fraction = Math.min(speed / MAX_SPEED, 1);
    const valueEnd = startAngle + sweepAngle * fraction;

    // Gradient for value arc
    const grad = ctx.createLinearGradient(cx - r, cy, cx + r, cy);
    if (fraction < 0.7) {
        grad.addColorStop(0, '#06b6d4');
        grad.addColorStop(1, '#3b82f6');
    } else if (fraction < 0.9) {
        grad.addColorStop(0, '#06b6d4');
        grad.addColorStop(0.7, '#f59e0b');
        grad.addColorStop(1, '#f97316');
    } else {
        grad.addColorStop(0, '#f59e0b');
        grad.addColorStop(1, '#ef4444');
    }

    ctx.beginPath();
    ctx.arc(cx, cy, r, startAngle, valueEnd);
    ctx.strokeStyle = grad;
    ctx.lineWidth = 12;
    ctx.lineCap = 'round';
    ctx.stroke();

    // Tick marks
    for (let i = 0; i <= MAX_SPEED; i += 5) {
        const angle = startAngle + (sweepAngle * i) / MAX_SPEED;
        const isMajor = i % 10 === 0;
        const innerR = r - (isMajor ? 22 : 16);
        const outerR = r - 5;

        ctx.beginPath();
        ctx.moveTo(cx + innerR * Math.cos(angle), cy + innerR * Math.sin(angle));
        ctx.lineTo(cx + outerR * Math.cos(angle), cy + outerR * Math.sin(angle));
        ctx.strokeStyle = isMajor ? 'rgba(255,255,255,0.4)' : 'rgba(255,255,255,0.15)';
        ctx.lineWidth = isMajor ? 2 : 1;
        ctx.stroke();

        // Labels for major ticks
        if (isMajor) {
            const labelR = r - 34;
            ctx.fillStyle = 'rgba(255,255,255,0.35)';
            ctx.font = '500 11px "JetBrains Mono"';
            ctx.textAlign = 'center';
            ctx.textBaseline = 'middle';
            ctx.fillText(
                i.toString(),
                cx + labelR * Math.cos(angle),
                cy + labelR * Math.sin(angle)
            );
        }
    }

    // Needle
    const needleAngle = startAngle + sweepAngle * fraction;
    const needleLen = r - 30;
    ctx.beginPath();
    ctx.moveTo(cx, cy);
    ctx.lineTo(
        cx + needleLen * Math.cos(needleAngle),
        cy + needleLen * Math.sin(needleAngle)
    );
    ctx.strokeStyle = '#f1f5f9';
    ctx.lineWidth = 2.5;
    ctx.lineCap = 'round';
    ctx.stroke();

    // Center dot
    ctx.beginPath();
    ctx.arc(cx, cy, 6, 0, Math.PI * 2);
    ctx.fillStyle = '#f1f5f9';
    ctx.fill();
}

function drawBatteryGauge(ctx, w, h, soc) {
    ctx.clearRect(0, 0, w, h);
    const cx = w / 2, cy = h / 2;
    const r = Math.min(cx, cy) - 16;

    const startAngle = (135 * Math.PI) / 180;
    const endAngle = (405 * Math.PI) / 180;
    const sweepAngle = endAngle - startAngle;

    // Background track
    ctx.beginPath();
    ctx.arc(cx, cy, r, startAngle, endAngle);
    ctx.strokeStyle = 'rgba(255,255,255,0.06)';
    ctx.lineWidth = 14;
    ctx.lineCap = 'round';
    ctx.stroke();

    // Value arc
    const fraction = Math.min(soc / 100, 1);
    const valueEnd = startAngle + sweepAngle * fraction;

    // Color based on SOC level
    let color;
    if (soc > 50) {
        color = '#10b981'; // Green
    } else if (soc > 25) {
        color = '#f59e0b'; // Yellow
    } else if (soc > 10) {
        color = '#f97316'; // Orange
    } else {
        color = '#ef4444'; // Red
    }

    ctx.beginPath();
    ctx.arc(cx, cy, r, startAngle, valueEnd);
    ctx.strokeStyle = color;
    ctx.lineWidth = 14;
    ctx.lineCap = 'round';
    ctx.stroke();

    // Glow effect
    ctx.beginPath();
    ctx.arc(cx, cy, r, startAngle, valueEnd);
    ctx.strokeStyle = color;
    ctx.lineWidth = 18;
    ctx.lineCap = 'round';
    ctx.globalAlpha = 0.15;
    ctx.stroke();
    ctx.globalAlpha = 1;

    // SOC segment markers
    for (let pct = 0; pct <= 100; pct += 25) {
        const angle = startAngle + (sweepAngle * pct) / 100;
        const innerR = r - 10;
        const outerR = r + 10;
        ctx.beginPath();
        ctx.moveTo(cx + innerR * Math.cos(angle), cy + innerR * Math.sin(angle));
        ctx.lineTo(cx + outerR * Math.cos(angle), cy + outerR * Math.sin(angle));
        ctx.strokeStyle = 'rgba(255,255,255,0.2)';
        ctx.lineWidth = 1.5;
        ctx.stroke();
    }
}

// =============================================================================
// DOM Updates
// =============================================================================

function updateDOM() {
    // Speed
    $('#speed-value').textContent = Math.round(state.speed);

    // Battery
    $('#soc-value').textContent = Math.round(state.soc);
    $('#voltage-value').textContent = state.voltage.toFixed(1) + 'V';
    $('#current-value').textContent = state.current.toFixed(1) + 'A';

    // Stats
    $('#power-value').textContent = Math.abs(Math.round(state.power)) + ' W';
    $('#motor-temp-value').textContent = state.motorTemp.toFixed(1) + ' °C';
    $('#battery-temp-value').textContent = state.batteryTemp.toFixed(1) + ' °C';
    $('#range-value').textContent = state.rangeKm.toFixed(1) + ' km';
    $('#trip-value').textContent = state.tripKm.toFixed(2) + ' km';
    $('#odo-value').textContent = state.odometerKm.toFixed(2) + ' km';

    // State badges
    const stateBadge = $('#vehicle-state');
    stateBadge.textContent = state.vehicleState;
    stateBadge.setAttribute('data-state', state.vehicleState);

    const modeBadge = $('#drive-mode');
    modeBadge.textContent = state.driveMode;

    // Tyre
    $('#front-psi').textContent = state.frontPsi.toFixed(0) + ' PSI';
    $('#rear-psi').textContent = state.rearPsi.toFixed(0) + ' PSI';
    $('#front-speed-tyre').textContent = state.frontSpeedKmh.toFixed(1) + ' km/h';
    $('#rear-speed-tyre').textContent = state.rearSpeedKmh.toFixed(1) + ' km/h';

    // Tyre pressure coloring
    const frontEl = $('#front-psi');
    const rearEl = $('#rear-psi');
    frontEl.className = 'tyre-value' + (state.frontPsi < 35 ? ' critical' : state.frontPsi < 40 ? ' warn' : '');
    rearEl.className = 'tyre-value' + (state.rearPsi < 40 ? ' critical' : state.rearPsi < 45 ? ' warn' : '');

    // Alerts
    const alertsContainer = $('#alerts-container');
    if (state.warnings.length === 0 && state.dtcs.length === 0) {
        alertsContainer.innerHTML = '<div class="alert-none">✅ All systems nominal</div>';
    } else {
        let html = '';
        state.dtcs.forEach((dtc) => {
            html += `<div class="alert-item critical">🚨 ${dtc}</div>`;
        });
        state.warnings.forEach((w) => {
            html += `<div class="alert-item warning">⚠️ ${w}</div>`;
        });
        alertsContainer.innerHTML = html;
    }

    // Suspension bars
    const susMax = 30; // mm max travel display
    const susF = Math.min(state.susFront / susMax * 100, 100);
    const susR = Math.min(state.susRear / susMax * 100, 100);
    const vibPct = Math.min(state.vibration / 1.5 * 100, 100);
    $('#sus-front-bar').style.width = susF + '%';
    $('#sus-rear-bar').style.width = susR + '%';
    $('#vib-bar').style.width = vibPct + '%';
    $('#sus-front-val').textContent = state.susFront.toFixed(1) + ' mm';
    $('#sus-rear-val').textContent = state.susRear.toFixed(1) + ' mm';
    $('#vib-val').textContent = state.vibration.toFixed(2) + ' g';

    // Brake light
    const brakeEl = $('#brake-light-ind');
    brakeEl.className = 'brake-light ' + state.brakeLight.toLowerCase();

    // Clock
    const now = new Date();
    $('#clock').textContent = now.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' });

    // Uptime
    const mins = Math.floor(state.uptimeS / 60);
    const secs = Math.floor(state.uptimeS % 60);
    $('#uptime').textContent = `Uptime: ${mins}m ${secs}s`;
}

// =============================================================================
// Animation Loop
// =============================================================================

function lerp(a, b, t) { return a + (b - a) * t; }

function animationLoop() {
    // Smooth interpolation
    state.speed = lerp(state.speed, state.targetSpeed, 0.12);
    state.soc = lerp(state.soc, state.targetSoc, 0.08);

    // Draw gauges
    const dpr = window.devicePixelRatio || 1;

    // Speed gauge
    const sw = speedCanvas.width, sh = speedCanvas.height;
    drawSpeedGauge(speedCtx, sw, sh, state.speed);

    // Battery gauge
    const bw = batteryCanvas.width, bh = batteryCanvas.height;
    drawBatteryGauge(battCtx, bw, bh, state.soc);

    // Update DOM text
    updateDOM();

    requestAnimationFrame(animationLoop);
}

// =============================================================================
// Demo Mode (generates test data without WebSocket)
// =============================================================================

function runDemoMode() {
    let t = 0;
    setInterval(() => {
        t += 0.1;
        const cycle = t % 25;

        // Simulate ride pattern from steering_service
        let speed = 0, brakeLight = 'OFF';

        if (cycle < 3) {
            speed = (cycle / 3) * 20;
        } else if (cycle < 8) {
            speed = 18 + Math.sin(t * 0.5) * 2;
        } else if (cycle < 10) {
            speed = 18 * (1 - (cycle - 8) / 2);
        } else if (cycle < 12) {
            speed = 18 * (1 - (cycle - 8) / 4);
            brakeLight = 'ON';
        } else if (cycle < 15) {
            speed = ((cycle - 12) / 3) * 25;
        } else if (cycle < 20) {
            speed = 23 + Math.sin(t * 0.3) * 3;
        } else if (cycle < 22) {
            speed = 23 * (1 - (cycle - 20) / 2);
            brakeLight = (cycle - 20) > 1 ? 'FLASH' : 'ON';
        } else {
            speed = 0;
        }

        state.targetSpeed = Math.max(0, speed);
        state.targetSoc = Math.max(0, 85 - t * 0.02);
        state.voltage = 30 + state.soc * 0.12;
        state.current = speed > 1 ? speed * 0.5 + Math.random() * 2 : 0.2;
        state.power = state.voltage * state.current;
        state.motorTemp = 25 + speed * 0.8 + Math.sin(t * 0.1) * 2;
        state.batteryTemp = 25 + state.current * 0.3 + Math.sin(t * 0.05);
        state.rangeKm = (state.soc / 100) * 35;
        state.tripKm += speed / 3600 * 0.1;
        state.odometerKm += speed / 3600 * 0.1;
        state.frontPsi = 48 - t * 0.001 + Math.sin(t) * 0.2;
        state.rearPsi = 52 - t * 0.001 + Math.sin(t * 0.7) * 0.3;
        state.frontSpeedKmh = speed;
        state.rearSpeedKmh = speed + Math.random() * 0.3;
        state.brakeLight = brakeLight;
        state.uptimeS = t;

        // State machine
        if (speed > 2 && brakeLight === 'OFF') {
            state.vehicleState = 'DRIVE';
        } else if (brakeLight !== 'OFF') {
            state.vehicleState = 'BRAKING';
        } else if (speed < 0.5 && cycle > 2) {
            state.vehicleState = 'READY';
        }

        // Suspension simulation
        const sf = speed > 1 ? 1 : 0.3;
        state.susFront = 3 + Math.sin(t * 3) * 2 * sf + Math.random() * sf;
        state.susRear = 4 + Math.sin(t * 2.7) * 2.5 * sf + Math.random() * sf;
        state.vibration = speed > 1 ? 0.1 + Math.random() * 0.15 * sf : 0.02;

        // Clear warnings/dtcs periodically
        if (state.soc < 15) {
            state.warnings = ['LOW_BATTERY'];
        } else {
            state.warnings = [];
        }
        state.dtcs = [];

    }, 100);
}

// =============================================================================
// Initialization
// =============================================================================

function init() {
    console.log('[SDES] Dashboard initializing...');

    // Set up HiDPI canvases
    setupCanvas(speedCanvas, 320, 320);
    setupCanvas(batteryCanvas, 280, 280);

    // Try WebSocket connection
    connectWS();

    // Start demo mode after 3s if no WS connection
    if (DEMO_MODE) {
        setTimeout(() => {
            if (!state.connected) {
                console.log('[SDES] No WebSocket, running demo mode');
                updateConnectionBanner(false);
                $('#connection-text').textContent = 'Demo Mode (no SDES backend)';
                runDemoMode();
            }
        }, 3000);
    }

    // Start render loop
    animationLoop();
}

function setupCanvas(canvas, w, h) {
    const dpr = window.devicePixelRatio || 1;
    canvas.width = w * dpr;
    canvas.height = h * dpr;
    canvas.style.width = w + 'px';
    canvas.style.height = h + 'px';
    const ctx = canvas.getContext('2d');
    ctx.scale(dpr, dpr);
    // Reset the drawing dimensions to logical pixels
    canvas.logicalWidth = w;
    canvas.logicalHeight = h;
}

// Override draw functions to use logical dimensions
const origDrawSpeed = drawSpeedGauge;
const origDrawBatt = drawBatteryGauge;

// Launch
document.addEventListener('DOMContentLoaded', init);
