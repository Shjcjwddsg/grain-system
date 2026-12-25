/* 全屏数据大屏：KPI + 状态环图 + 类型柱状 + 24h 趋势 + 实时告警 + 温度排行
 * 每 3 秒自动刷新；支持全屏显示 */
const charts = {};
let alertOffset = 0;

const STATUS_LABEL = { normal: '正常', warning: '预警', fault: '故障', stopped: '停机' };
const STATUS_COLOR = { normal: '#22c55e', warning: '#eab308', fault: '#ef4444', stopped: '#94a3b8' };

function initCharts() {
  charts.status = echarts.init(document.getElementById('sc-status'));
  charts.type = echarts.init(document.getElementById('sc-type'));
  charts.trend = echarts.init(document.getElementById('sc-trend'));
  window.addEventListener('resize', () => Object.values(charts).forEach(c => c.resize()));
}

const AXIS_TEXT = { color: '#b9a37f', fontSize: 11 };
const SPLIT_LINE = { lineStyle: { color: 'rgba(232,184,75,.08)' } };

function renderStatus(s) {
  const data = Object.entries(s.status_count).map(([k, v]) => ({
    name: STATUS_LABEL[k] || k, value: v, itemStyle: { color: s.status_color[k] || STATUS_COLOR[k] }
  }));
  charts.status.setOption({
    tooltip: { trigger: 'item' },
    legend: { bottom: 0, textStyle: { color: '#e8dcc4', fontSize: 11 } },
    series: [{
      type: 'pie', radius: ['48%', '72%'], center: ['50%', '47%'],
      label: { color: '#cbd5e1', fontSize: 11, formatter: '{b} {c}' },
      labelLine: { lineStyle: { color: '#64748b' } },
      itemStyle: { borderColor: '#1a120b', borderWidth: 2 },
      data
    }]
  }, true);
}

function renderType(s) {
  const names = Object.values(s.type_name);
  const values = Object.keys(s.type_name).map(k => ({ value: s.type_count[k] || 0, itemStyle: { color: '#e8b84b' } }));
  charts.type.setOption({
    tooltip: { trigger: 'axis' },
    grid: { left: 40, right: 16, top: 24, bottom: 28 },
    xAxis: { type: 'category', data: names, axisTick: { show: false },
      axisLabel: { ...AXIS_TEXT, interval: 0 },
      axisLine: { lineStyle: { color: 'rgba(232,184,75,.18)' } } },
    yAxis: { type: 'value', minInterval: 1, axisLabel: AXIS_TEXT, splitLine: SPLIT_LINE },
    series: [{
      type: 'bar', data: values, barWidth: '42%',
      label: { show: true, position: 'top', color: '#e2e8f0', fontSize: 11 },
      itemStyle: { borderRadius: [5, 5, 0, 0] }
    }]
  }, true);
}

function renderTrend(t) {
  charts.trend.setOption({
    tooltip: { trigger: 'axis' },
    legend: { top: 0, textStyle: { color: '#e8dcc4', fontSize: 11 }, data: ['温度', '转速'] },
    grid: { left: 40, right: 40, top: 34, bottom: 24 },
    xAxis: { type: 'category', data: t.labels, boundaryGap: false, axisLabel: AXIS_TEXT,
      axisTick: { show: false }, axisLine: { lineStyle: { color: 'rgba(232,184,75,.18)' } } },
    yAxis: [
      { type: 'value', axisLabel: AXIS_TEXT, splitLine: SPLIT_LINE },
      { type: 'value', axisLabel: AXIS_TEXT, splitLine: { show: false } }
    ],
    series: [
      { name: '温度', type: 'line', smooth: true, symbol: 'none', data: t.temperature,
        lineStyle: { width: 2, color: '#f0a35e' }, itemStyle: { color: '#f0a35e' },
        areaStyle: { color: 'rgba(240,163,94,.12)' } },
      { name: '转速', type: 'line', smooth: true, symbol: 'none', yAxisIndex: 1, data: t.speed,
        lineStyle: { width: 2, color: '#d8c08a' }, itemStyle: { color: '#d8c08a' } }
    ]
  }, true);
}

function renderAlerts(list) {
  const box = document.getElementById('sc-alerts');
  if (!list.length) { box.innerHTML = '<div class="muted" style="padding:16px;">暂无告警</div>'; return; }
  box.innerHTML = list.map(a => `
    <div class="sc-alert ${a.alert_level === 'fault' ? '' : 'warning'} ${a.handled ? 'handled' : ''}">
      <span class="a-time">${a.occurred_at.slice(5, 16)}</span>
      <span class="a-code">${esc(a.device_code)}</span>
      <span class="a-text" title="${esc(a.alert_type)}：${esc(a.content)}">${esc(a.content)}</span>
      <span class="a-state" title="${a.handled ? '已处理' : '未处理'}"><i data-ico="${a.handled ? 'check-circle' : 'alert-circle'}"></i></span>
    </div>`).join('');
  if (window.applyIcons) applyIcons(box);
}

function renderRank(list, metric) {
  const box = document.getElementById('sc-rank');
  const key = metric || 'temperature';
  const vals = list.map(x => x[key] || 0);
  const max = Math.max(...vals, 1);
  const unit = key === 'temperature' ? '℃' : (key === 'load_rate' ? '%' : 'm/min');
  box.innerHTML = list.map((x, i) => `
    <div class="sc-rank-row">
      <span class="r-idx">${i + 1}</span>
      <span class="r-name" title="${esc(x.device_name)}">${esc(x.device_code)}</span>
      <span class="r-bar"><i style="width:${Math.min(100, x[key] / max * 100)}%"></i></span>
      <span class="r-val">${x[key]}${unit}</span>
    </div>`).join('');
}

async function loadAll() {
  try {
    const [s, t, rank, alerts] = await Promise.all([
      apiGet('/api/dashboard/summary'),
      apiGet('/api/dashboard/trend?hours=24&buckets=24'),
      apiGet('/api/dashboard/ranking?metric=temperature&limit=6'),
      apiGet('/api/alerts?size=10')
    ]);
    document.getElementById('sc-total').textContent = s.device_total;
    document.getElementById('sc-normal').textContent = s.status_count.normal || 0;
    document.getElementById('sc-warning').textContent = s.status_count.warning || 0;
    document.getElementById('sc-fault').textContent = s.status_count.fault || 0;
    document.getElementById('sc-unhandled').textContent = s.unhandled_alerts;
    document.getElementById('sc-today').textContent = `告警 ${s.today_alerts} / 采集 ${s.today_records}`;
    renderStatus(s);
    renderType(s);
    renderTrend(t);
    renderAlerts(alerts.list || []);
    renderRank(rank.list || [], rank.metric);
  } catch (e) {
    console.error(e);
  }
}

function tickClock() {
  const d = new Date();
  const p = n => String(n).padStart(2, '0');
  document.getElementById('screen-clock').textContent =
    `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`;
}

function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"]/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
}

window.addEventListener('load', () => {
  initCharts();
  tickClock();
  setInterval(tickClock, 1000);
  loadAll();
  setInterval(loadAll, 3000);
  document.getElementById('btn-fs').onclick = () => {
    if (!document.fullscreenElement) document.documentElement.requestFullscreen().catch(() => {});
    else document.exitFullscreen();
  };
});
