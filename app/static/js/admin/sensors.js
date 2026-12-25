/* 传感系统：传感器实时读数（传感器 → 采集网关 → 数据端 → 三维/大屏）
 * 数据来源 GET /api/sensors；优先 SSE 实时推送，失败自动降级 2 秒轮询 */
let sensorData = null;
let sse = null, sseFailures = 0, pollTimer = null, lastPush = 0;

const SENSOR_COLORS = {
  normal: '#4a9a4a', warning: '#d99a1f', fault: '#cf4a36', offline: '#b9a37f', stopped: '#9a8a73'
};

function setLink(text, cls) {
  const el = document.getElementById('sensor-link');
  const span = el.querySelector('span');
  if (span) span.textContent = text; else el.textContent = text;
  el.className = 'sync-hint ' + (cls || '');
}

function renderSensors(data) {
  sensorData = data;
  const s = data.summary;
  document.getElementById('sensor-total').textContent = s.sensor_total;
  document.getElementById('sensor-online').textContent = s.online;
  document.getElementById('sensor-abnormal').textContent = s.abnormal;
  document.getElementById('sensor-today').textContent = Number(s.today_samples).toLocaleString('zh-CN');
  document.getElementById('flow-sensors').textContent = s.online + ' / ' + s.sensor_total;
  document.getElementById('flow-interval').textContent = data.interval + ' s';
  document.getElementById('flow-records').textContent = Number(s.record_total).toLocaleString('zh-CN') + ' 条';
  document.getElementById('flow-last').textContent = (data.server_time || '').slice(11);
  document.getElementById('feed-total').textContent = Number(s.record_total).toLocaleString('zh-CN');

  const typeSel = document.getElementById('sensor-type');
  if (typeSel.options.length <= 1) {
    (data.sensor_types || []).forEach(t => {
      const o = document.createElement('option');
      o.value = t.key;
      o.textContent = t.name;
      typeSel.appendChild(o);
    });
  }
  renderCards();
  renderFeed(data.latest_records || []);
}

function visibleSensors() {
  if (!sensorData) return [];
  const q = (document.getElementById('sensor-search').value || '').trim().toLowerCase();
  const type = document.getElementById('sensor-type').value;
  const state = document.getElementById('sensor-state').value;
  return sensorData.sensors.filter(s => {
    if (type && s.type !== type) return false;
    if (state && s.state !== state) return false;
    if (q && !(s.device_code + ' ' + s.device_name + ' ' + s.code + ' ' + s.name)
      .toLowerCase().includes(q)) return false;
    return true;
  });
}

function renderCards() {
  const grid = document.getElementById('sensor-grid');
  const list = visibleSensors();
  document.getElementById('sensor-count').textContent = list.length;
  if (!list.length) {
    grid.innerHTML = '<div class="empty">没有匹配的传感器</div>';
    return;
  }
  // 按设备分组：一台设备一张卡片，卡片内显示该设备的各测点实时值
  const groups = new Map();
  list.forEach(s => {
    if (!groups.has(s.device_id)) groups.set(s.device_id, { head: s, items: [] });
    groups.get(s.device_id).items.push(s);
  });
  grid.innerHTML = [...groups.values()].map(g => {
    const h = g.head;
    return `<div class="sensor-card">
      <div class="s-head">
        <span class="s-dot" style="background:${h.device_status_color};box-shadow:0 0 6px ${h.device_status_color}"></span>
        <span class="s-code">${esc(h.device_code)}</span>
        <span class="s-name" title="${esc(h.device_name)}">${esc(h.device_name)}</span>
        <span class="s-devstate" style="color:${h.device_status_color}">${esc(h.device_status_name)}</span>
      </div>
      <div class="s-values">
        ${g.items.map(x => `
          <div class="s-val ${x.state}" title="${esc(x.code)} · ${esc(x.state_name)} · ${esc(x.collected_at)}">
            <span class="s-ico">${window.icon(x.icon)}</span>
            <span class="s-num">${x.value == null ? '--' : x.value}</span>
            <span class="s-unit">${esc(x.unit)}</span>
            <span class="s-state" data-state="${x.state}"></span>
          </div>`).join('')}
      </div>
    </div>`;
  }).join('');
}

function renderFeed(list) {
  const box = document.getElementById('feed-list');
  if (!list.length) { box.innerHTML = '<div class="empty">暂无数据</div>'; return; }
  box.innerHTML = list.map(r => `
    <div class="feed-item" title="电流 ${r.current_a} A">
      <span class="feed-dot" style="background:${SENSOR_COLORS[r.status] || '#b9a37f'}"></span>
      <span class="feed-dev">${esc(r.device_code)}</span>
      <span class="feed-time">${(r.collected_at || '').slice(11)}</span>
      <span class="feed-vals">
        <span title="温度">${r.temperature}℃</span>
        <span title="转速">${r.speed}</span>
        <span title="负载">${r.load_rate}%</span>
        <span title="电流">${r.current_a}A</span>
      </span>
    </div>`).join('');
}

/* ---------------- 实时推送：SSE 优先，失败自动降级轮询 ---------------- */
function stopSSE() {
  if (sse) { try { sse.close(); } catch (e) {} sse = null; }
}

function startSSE() {
  if (!window.EventSource) { startPolling('浏览器不支持推送，已改用轮询'); return; }
  setLink('连接中…', '');
  try {
    sse = new EventSource('/api/stream/sensors?token=' + encodeURIComponent(Auth.token));
  } catch (e) { startPolling('推送连接失败，已改用轮询'); return; }
  sse.onopen = () => { sseFailures = 0; setLink('SSE 实时', 'ok'); };
  sse.addEventListener('sensors', ev => {
    try {
      lastPush = Date.now();
      setLink('SSE 实时', 'ok');
      renderSensors(JSON.parse(ev.data));
    } catch (e) { /* 忽略单条解析错误 */ }
  });
  sse.onerror = () => {
    sseFailures++;
    setLink('重连中…', 'warn');
    if (sseFailures >= 3) { stopSSE(); startPolling('推送不可用，已改用轮询'); }
  };
  setInterval(() => {
    if (sse && lastPush && Date.now() - lastPush > 25000) {
      stopSSE();
      startPolling('推送超时，已改用轮询');
    }
  }, 10000);
}

function startPolling(reason) {
  if (pollTimer) return;
  setLink(reason || '轮询 2s', 'poll');
  if (reason) toast(reason, 'info', 2500);
  const run = async () => {
    try { renderSensors(await apiGet('/api/sensors')); }
    catch (e) { setLink('连接中断', 'warn'); }
  };
  run();
  pollTimer = setInterval(run, 2000);
}

/* ---------------- 手动采集：传感器 → 数据端立即更新 ---------------- */
async function sampleNow() {
  const btn = document.getElementById('btn-sample');
  btn.disabled = true;
  try {
    const data = await apiPost('/api/sensors/sample');
    renderSensors(data);
    toast(`已采集 ${data.collected_devices} 台设备数据，数据端已更新`, 'success');
  } catch (e) {
    toast(e.message, 'error');
  } finally {
    btn.disabled = false;
  }
}

window.addEventListener('load', async () => {
  initLayout();
  if (!Auth.canWrite) document.getElementById('btn-sample').style.display = 'none';
  ['sensor-search', 'sensor-type', 'sensor-state'].forEach(id => {
    document.getElementById(id).addEventListener(id === 'sensor-search' ? 'input' : 'change', renderCards);
  });
  document.getElementById('btn-sample').onclick = sampleNow;
  try {
    renderSensors(await apiGet('/api/sensors'));
    // 可用 ?nosse=1 强制轮询（调试 / 代理环境不支持 SSE 时）
    if (/[?&]nosse=1/.test(location.search)) startPolling(); else startSSE();
  } catch (e) {
    toast(e.message, 'error');
    startPolling('加载失败，已改用轮询');
  }
});
