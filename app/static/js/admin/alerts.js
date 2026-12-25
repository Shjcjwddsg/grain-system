/* 异常告警管理：条件查询、人工登记、处理闭环、删除；处理后联动三维场景颜色 */
let page = 1, size = 15, devices = [];

async function loadDevices() {
  devices = await apiGet('/api/devices/all');
  const opts = devices.map(d => `<option value="${d.id}">${d.device_code} - ${d.device_name}</option>`).join('');
  document.getElementById('f-device').innerHTML = '<option value="">全部设备</option>' + opts;
  document.getElementById('a-device').innerHTML = '<option value="">请选择设备</option>' + opts;
}

async function loadList() {
  const params = {
    device_id: document.getElementById('f-device').value,
    alert_level: document.getElementById('f-level').value,
    handled: document.getElementById('f-handled').value,
    keyword: document.getElementById('f-keyword').value.trim(),
    page, size
  };
  const data = await apiGet('/api/alerts' + qs(params));
  const tbody = document.getElementById('tbody');
  tbody.innerHTML = data.list.length ? data.list.map(a => `
    <tr>
      <td>${a.occurred_at}</td>
      <td><b>${esc(a.device_code)}</b></td>
      <td>${esc(a.device_name)}</td>
      <td>${esc(a.alert_type)}</td>
      <td>${a.alert_level === 'fault' ? '<span class="tag tag-fault">故障</span>' : '<span class="tag tag-warning">预警</span>'}</td>
      <td style="max-width:280px;">${esc(a.content)}</td>
      <td>${a.handled ? '<span class="tag tag-handled">已处理</span>' : '<span class="tag tag-unhandled">未处理</span>'}</td>
      <td style="font-size:12px;">${a.handled ? esc(a.handled_by) + '<br><span class="muted">' + a.handled_at + '</span>' : '<span class="muted">—</span>'}</td>
      <td class="ops">
        ${!a.handled && Auth.canWrite ? `<button class="row-btn warn" title="处理" aria-label="处理" onclick='openHandle(${a.id})'><i data-ico="check"></i></button>` : ''}
        ${a.handled ? `<span class="row-note" title="${esc(a.handle_remark)}"><i data-ico="check-circle"></i></span>` : ''}
        ${Auth.canWrite ? `<button class="row-btn danger" title="删除" aria-label="删除" onclick='delAlert(${a.id})'><i data-ico="trash"></i></button>` : ''}
      </td>
    </tr>`).join('') : '<tr><td colspan="9" class="empty">无告警</td></tr>';
  if (window.applyIcons) applyIcons(tbody);
  renderPagination(document.getElementById('pager'), page, data.total, size, p => { page = p; loadList(); });
}

function openAdd() {
  document.getElementById('a-device').value = '';
  document.getElementById('a-type').selectedIndex = 0;
  document.getElementById('a-level').value = 'warning';
  document.getElementById('a-content').value = '';
  showModal('alert-modal');
}

async function saveAlert() {
  const body = {
    device_id: parseInt(document.getElementById('a-device').value),
    alert_type: document.getElementById('a-type').value,
    alert_level: document.getElementById('a-level').value,
    content: document.getElementById('a-content').value.trim()
  };
  if (!body.device_id) return toast('请选择所属设备', 'error');
  if (!body.content) return toast('请填写告警内容', 'error');
  try {
    await apiPost('/api/alerts', body);
    toast('告警已登记，设备状态已联动变色', 'success');
    hideModal('alert-modal');
    page = 1; loadList();
  } catch (e) { toast(e.message, 'error'); }
}

async function openHandle(id) {
  // 从当前列表数据中获取详情
  const list = (await apiGet('/api/alerts' + qs({ page, size,
    device_id: document.getElementById('f-device').value,
    alert_level: document.getElementById('f-level').value,
    handled: document.getElementById('f-handled').value,
    keyword: document.getElementById('f-keyword').value.trim() }))).list;
  const a = list.find(x => x.id === id);
  if (!a) return toast('未找到该告警，请刷新重试', 'error');
  document.getElementById('h-id').value = id;
  const infoEl = document.getElementById('handle-info');
  infoEl.innerHTML =
    `<b>${esc(a.device_code)} ${esc(a.device_name)}</b>` +
    `<span class="handle-meta"><i data-ico="alert-triangle"></i>${esc(a.alert_type)} · ${a.alert_level === 'fault' ? '故障' : '预警'}</span>` +
    `<span class="handle-meta"><i data-ico="clock"></i>${a.occurred_at}</span>` +
    `<span class="handle-meta"><i data-ico="file-text"></i>${esc(a.content)}</span>`;
  if (window.applyIcons) applyIcons(infoEl);
  document.getElementById('h-remark').value = '';
  showModal('handle-modal');
}

async function submitHandle() {
  const id = document.getElementById('h-id').value;
  const remark = document.getElementById('h-remark').value.trim();
  if (!remark) return toast('请填写处理说明', 'error');
  try {
    await apiPost(`/api/alerts/${id}/handle`, { handle_remark: remark });
    toast('告警已处理，三维场景设备颜色已联动恢复', 'success');
    hideModal('handle-modal');
    loadList();
  } catch (e) { toast(e.message, 'error'); }
}

async function delAlert(id) {
  if (!confirmBox('确定删除该条告警记录？')) return;
  try { await apiDel('/api/alerts/' + id); toast('已删除', 'success'); loadList(); }
  catch (e) { toast(e.message, 'error'); }
}

window.addEventListener('load', async () => {
  initLayout();
  if (!Auth.canWrite) document.getElementById('btn-add').style.display = 'none';
  document.getElementById('btn-search').onclick = () => { page = 1; loadList(); };
  document.getElementById('btn-reset').onclick = () => {
    ['f-device', 'f-level', 'f-handled', 'f-keyword'].forEach(i => document.getElementById(i).value = '');
    page = 1; loadList();
  };
  document.getElementById('f-keyword').onkeydown = e => { if (e.key === 'Enter') { page = 1; loadList(); } };
  document.getElementById('btn-add').onclick = openAdd;
  document.getElementById('btn-save').onclick = saveAlert;
  document.getElementById('btn-handle').onclick = submitHandle;
  try { await loadDevices(); await loadList(); }
  catch (e) { toast(e.message, 'error'); }
});
