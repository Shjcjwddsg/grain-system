/* 运行数据管理：多条件分页查询、手工录入、编辑、删除；录入数据联动设备状态 */
let page = 1, size = 15, devices = [], editingId = null;

async function loadDevices() {
  devices = await apiGet('/api/devices/all');
  const opts = '<option value="">请选择设备</option>' +
    devices.map(d => `<option value="${d.id}">${d.device_code} - ${d.device_name}</option>`).join('');
  document.getElementById('r-device').innerHTML = opts;
  document.getElementById('f-device').innerHTML = '<option value="">全部设备</option>' +
    devices.map(d => `<option value="${d.id}">${d.device_code} - ${d.device_name}</option>`).join('');
}

async function loadList() {
  const params = {
    device_id: document.getElementById('f-device').value,
    status: document.getElementById('f-status').value,
    start: document.getElementById('f-start').value,
    end: document.getElementById('f-end').value,
    page, size
  };
  const data = await apiGet('/api/records' + qs(params));
  window._cache = {};
  data.list.forEach(r => { window._cache[r.id] = r; });
  const tbody = document.getElementById('tbody');
  tbody.innerHTML = data.list.length ? data.list.map(r => `
    <tr>
      <td>${r.collected_at}</td>
      <td><b>${esc(r.device_code)}</b></td>
      <td>${esc(r.device_name)}</td>
      <td>${r.speed}</td>
      <td>${r.temperature >= 60 ? '<span style="color:#dc2626;font-weight:700;">' + r.temperature + '</span>' : r.temperature}</td>
      <td>${r.load_rate}</td>
      <td>${r.current_a}</td>
      <td>${statusTag(r.status)}</td>
      <td class="ops">
        ${Auth.canWrite ? `<button class="row-btn" title="编辑" aria-label="编辑" onclick='openEdit(${r.id})'><i data-ico="edit"></i></button>
        <button class="row-btn danger" title="删除" aria-label="删除" onclick='delRecord(${r.id})'><i data-ico="trash"></i></button>` : ''}
      </td>
    </tr>`).join('') : '<tr><td colspan="9" class="empty">无数据</td></tr>';
  if (window.applyIcons) applyIcons(tbody);
  renderPagination(document.getElementById('pager'), page, data.total, size, p => { page = p; loadList(); });
}

function nowLocal() {
  const d = new Date();
  d.setMinutes(d.getMinutes() - d.getTimezoneOffset());
  return d.toISOString().slice(0, 19);
}

function openAdd() {
  editingId = null;
  document.getElementById('modal-title').textContent = '手工录入运行数据';
  ['r-id', 'r-speed', 'r-temp', 'r-load', 'r-current', 'r-remark'].forEach(i => document.getElementById(i).value = '');
  document.getElementById('r-device').value = '';
  document.getElementById('r-status').value = 'normal';
  document.getElementById('r-time').value = nowLocal();
  showModal('record-modal');
}

async function openEdit(id) {
  editingId = id;
  // 从当前列表行取基础数据（简单起见，编辑弹窗通过列表页缓存）
  const item = window._cache && window._cache[id];
  if (!item) { toast('数据已过期，请刷新后重试', 'error'); return; }
  document.getElementById('modal-title').textContent = '编辑运行数据';
  document.getElementById('r-id').value = item.id;
  document.getElementById('r-device').value = item.device_id;
  document.getElementById('r-speed').value = item.speed;
  document.getElementById('r-temp').value = item.temperature;
  document.getElementById('r-load').value = item.load_rate;
  document.getElementById('r-current').value = item.current_a;
  document.getElementById('r-status').value = item.status;
  document.getElementById('r-time').value = item.collected_at.replace(' ', 'T');
  document.getElementById('r-remark').value = item.remark;
  showModal('record-modal');
}

async function saveRecord() {
  const body = {
    device_id: parseInt(document.getElementById('r-device').value),
    speed: parseFloat(document.getElementById('r-speed').value) || 0,
    temperature: parseFloat(document.getElementById('r-temp').value) || 0,
    load_rate: parseFloat(document.getElementById('r-load').value) || 0,
    current_a: parseFloat(document.getElementById('r-current').value) || 0,
    status: document.getElementById('r-status').value,
    remark: document.getElementById('r-remark').value.trim()
  };
  const t = document.getElementById('r-time').value;
  if (t) body.collected_at = t.replace('T', ' ');
  if (!body.device_id) return toast('请选择所属设备', 'error');
  try {
    if (editingId) {
      await apiPut('/api/records/' + editingId, body);
      toast('运行数据已更新', 'success');
    } else {
      await apiPost('/api/records', body);
      toast('运行数据已录入，设备状态已联动更新', 'success');
      page = 1;
    }
    hideModal('record-modal');
    loadList();
  } catch (e) { toast(e.message, 'error'); }
}

async function delRecord(id) {
  if (!confirmBox('确定删除该条运行数据？')) return;
  try { await apiDel('/api/records/' + id); toast('已删除', 'success'); loadList(); }
  catch (e) { toast(e.message, 'error'); }
}

window.addEventListener('load', async () => {
  initLayout();
  if (!Auth.canWrite) document.getElementById('btn-add').style.display = 'none';
  document.getElementById('btn-search').onclick = () => { page = 1; loadList(); };
  document.getElementById('btn-reset').onclick = () => {
    ['f-device', 'f-status', 'f-start', 'f-end'].forEach(i => document.getElementById(i).value = '');
    page = 1; loadList();
  };
  document.getElementById('btn-add').onclick = openAdd;
  document.getElementById('btn-save').onclick = saveRecord;
  try {
    await loadDevices();
    await loadList();
  } catch (e) { toast(e.message, 'error'); }
});
