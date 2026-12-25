/* 历史趋势页：设备 + 时间范围 -> ECharts 趋势图 + 统计；支持导出 CSV */
let trChart = null;
let trDevices = [];

async function loadDevices() {
  trDevices = await apiGet('/api/devices/all');
  const sel = document.getElementById('tr-device');
  sel.innerHTML = trDevices.map(d =>
    `<option value="${d.id}">${esc(d.device_code)} · ${esc(d.device_name)}（${esc(d.warehouse)}）</option>`).join('');
  if (trDevices.length) sel.value = trDevices[0].id;
}

async function loadTrend() {
  const id = document.getElementById('tr-device').value;
  const hours = document.getElementById('tr-hours').value;
  if (!id) return;
  const data = await apiGet(`/api/devices/${id}/history?hours=${hours}&points=240`);
  const series = data.series || [];
  const d = data.device || {};
  document.getElementById('tr-title').textContent = `${d.device_code || ''} ${d.device_name || ''}`;
  if (!trChart) trChart = echarts.init(document.getElementById('tr-chart'));
  trChart.setOption({
    tooltip: { trigger: 'axis' },
    legend: { top: 0, data: ['温度', '转速', '负载'] },
    grid: { left: 46, right: 46, top: 40, bottom: 28 },
    xAxis: { type: 'time', axisLabel: { hideOverlap: true },
      axisLine: { lineStyle: { color: 'rgba(168,104,31,.15)' } } },
    yAxis: [
      { type: 'value', position: 'left', splitLine: { lineStyle: { color: 'rgba(168,104,31,.08)' } } },
      { type: 'value', position: 'right', splitLine: { show: false } }
    ],
    series: [
      { name: '温度', type: 'line', smooth: true, symbol: 'none', data: series.map(x => [x.ts, x.temperature]),
        lineStyle: { width: 2, color: '#d9772b' }, itemStyle: { color: '#d9772b' } },
      { name: '转速', type: 'line', smooth: true, symbol: 'none', yAxisIndex: 1, data: series.map(x => [x.ts, x.speed]),
        lineStyle: { width: 2, color: '#8a5520' }, itemStyle: { color: '#8a5520' } },
      { name: '负载', type: 'line', smooth: true, symbol: 'none', yAxisIndex: 1, data: series.map(x => [x.ts, x.load_rate]),
        lineStyle: { width: 1.5, color: '#c9a24a', type: 'dashed' }, itemStyle: { color: '#c9a24a' } }
    ]
  }, true);
  const s = data.stats || {};
  document.getElementById('tr-temp-avg').textContent = s.temperature ? s.temperature.avg : '-';
  document.getElementById('tr-temp-max').textContent = s.temperature ? s.temperature.max : '-';
  document.getElementById('tr-speed-avg').textContent = s.speed ? s.speed.avg : '-';
  document.getElementById('tr-load-avg').textContent = s.load_rate ? s.load_rate.avg : '-';
}

/** 通过带 token 的 URL 下载 CSV */
function downloadCsv(url) {
  const sep = url.includes('?') ? '&' : '?';
  window.location.href = url + sep + 'token=' + encodeURIComponent(Auth.token);
}

window.addEventListener('load', async () => {
  initLayout();
  try {
    await loadDevices();
    await loadTrend();
  } catch (e) { toast(e.message, 'error'); }
  document.getElementById('tr-query').onclick = () => loadTrend().catch(e => toast(e.message, 'error'));
  document.getElementById('tr-device').onchange = () => loadTrend().catch(() => {});
  document.getElementById('tr-hours').onchange = () => loadTrend().catch(() => {});
  document.getElementById('tr-export-records').onclick = () => {
    const id = document.getElementById('tr-device').value;
    downloadCsv(`/api/records/export?device_id=${id}`);
  };
  document.getElementById('tr-export-alerts').onclick = () => {
    const id = document.getElementById('tr-device').value;
    downloadCsv(`/api/alerts/export?device_id=${id}`);
  };
  window.addEventListener('resize', () => { if (trChart) trChart.resize(); });
});
