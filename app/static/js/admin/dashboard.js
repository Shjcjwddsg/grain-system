/* 运行总览仪表盘：统计卡片 + ECharts 图表 + 最新告警，30 秒自动刷新 */
let chartStatus, chartType, chartTrend;

async function loadSummary() {
  const s = await apiGet('/api/dashboard/summary');
  document.getElementById('st-total').textContent = s.device_total;
  document.getElementById('st-normal').textContent = s.status_count.normal || 0;
  document.getElementById('st-warning').textContent = s.status_count.warning || 0;
  document.getElementById('st-fault').textContent = s.status_count.fault || 0;
  document.getElementById('st-unhandled').textContent = s.unhandled_alerts;

  // 状态饼图
  const statusData = Object.entries(s.status_count)
    .filter(([, v]) => v > 0)
    .map(([k, v]) => ({ name: { normal: '正常', warning: '预警', fault: '故障', stopped: '停机' }[k],
      value: v, itemStyle: { color: s.status_color[k] } }));
  chartStatus.setOption({
    tooltip: { trigger: 'item' },
    legend: { bottom: 0 },
    series: [{
      type: 'pie', radius: ['42%', '68%'], center: ['50%', '46%'],
      label: { formatter: '{b}: {c}台 ({d}%)' },
      data: statusData
    }]
  }, true);

  // 类型柱状图
  const typeNames = Object.values(s.type_name);
  const typeValues = Object.keys(s.type_name).map(k => s.type_count[k] || 0);
  chartType.setOption({
    tooltip: { trigger: 'axis' },
    grid: { left: 42, right: 16, top: 24, bottom: 42 },
    xAxis: { type: 'category', data: typeNames, axisTick: { show: false },
      axisLabel: { fontSize: 11, color: '#8b7a63' },
      axisLine: { lineStyle: { color: 'rgba(168,104,31,.18)' } } },
    yAxis: { type: 'value', minInterval: 1,
      axisLabel: { fontSize: 11, color: '#8b7a63' },
      splitLine: { lineStyle: { color: 'rgba(168,104,31,.10)' } } },
    series: [{
      type: 'bar', data: typeValues, barWidth: '46%',
      itemStyle: { color: '#a8681f', borderRadius: [6, 6, 0, 0] },
      label: { show: true, position: 'top', color: '#6b4a24' }
    }]
  }, true);

  // 最新告警表
  const tbody = document.getElementById('latest-alerts');
  tbody.innerHTML = s.latest_alerts.length ? s.latest_alerts.map(a => `
    <tr>
      <td>${a.occurred_at}</td>
      <td>${esc(a.device_code)}</td>
      <td>${esc(a.device_name)}</td>
      <td>${esc(a.alert_type)}</td>
      <td>${a.alert_level === 'fault' ? '<span class="tag tag-fault"><i data-ico="alert-circle"></i>故障</span>' : '<span class="tag tag-warning"><i data-ico="alert-triangle"></i>预警</span>'}</td>
      <td style="max-width:340px;">${esc(a.content)}</td>
      <td>${a.handled ? '<span class="tag tag-handled"><i data-ico="check"></i>已处理</span>' : '<span class="tag tag-unhandled"><i data-ico="alert-circle"></i>未处理</span>'}</td>
    </tr>`).join('') : '<tr><td colspan="7" class="empty">暂无告警</td></tr>';
  if (window.applyIcons) applyIcons(tbody);
}

async function loadTrend() {
  const t = await apiGet('/api/dashboard/trend');
  chartTrend.setOption({
    tooltip: { trigger: 'axis' },
    legend: { data: ['转速', '温度'], top: 0 },
    grid: { left: 44, right: 44, top: 40, bottom: 24 },
    xAxis: { type: 'category', data: t.labels, boundaryGap: false, axisTick: { show: false } },
    yAxis: [
      { type: 'value', position: 'left', splitLine: { lineStyle: { color: 'rgba(168,104,31,.08)' } } },
      { type: 'value', position: 'right', splitLine: { show: false } }
    ],
    series: [
      { name: '转速', type: 'line', smooth: true, data: t.speed,
        itemStyle: { color: '#8a5520' }, areaStyle: { opacity: .10 } },
      { name: '温度', type: 'line', smooth: true, yAxisIndex: 1, data: t.temperature,
        itemStyle: { color: '#ef4444' } }
    ]
  }, true);
}

window.addEventListener('load', async () => {
  initLayout();
  chartStatus = echarts.init(document.getElementById('chart-status'));
  chartType = echarts.init(document.getElementById('chart-type'));
  chartTrend = echarts.init(document.getElementById('chart-trend'));
  window.addEventListener('resize', () => { chartStatus.resize(); chartType.resize(); chartTrend.resize(); });
  try {
    await loadSummary();
    await loadTrend();
  } catch (e) { toast(e.message, 'error'); }
  // 30 秒轮询刷新
  setInterval(() => { loadSummary().catch(() => {}); loadTrend().catch(() => {}); }, 30000);
});
