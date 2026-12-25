/* 设备台账管理：分页查询、新增、编辑、删除；修改状态/坐标联动三维场景 */
let page = 1, size = 10, meta = null, editingId = null;

async function loadMeta() {
  meta = await apiGet('/api/devices/meta');
  const typeOpts = Object.entries(meta.device_types)
    .map(([k, v]) => `<option value="${k}">${v}</option>`).join('');
  document.getElementById('d-type').innerHTML = typeOpts;
  document.getElementById('f-type').innerHTML =
    '<option value="">全部类型</option>' + typeOpts;
  // 选择设备类型时自动带出额定速度
  document.getElementById('d-type').onchange = function () {
    const map = { belt_conveyor: 120, bucket_elevator: 90, unloader: 60 };
    const inp = document.getElementById('d-rated');
    if (!inp.value) inp.value = map[this.value] || '';
  };
}

async function loadList() {
  const params = {
    keyword: document.getElementById('f-keyword').value.trim(),
    device_type: document.getElementById('f-type').value,
    status: document.getElementById('f-status').value,
    page, size
  };
  const data = await apiGet('/api/devices' + qs(params));
  const tbody = document.getElementById('tbody');
  if (!data.list.length) {
    tbody.innerHTML = '<tr><td colspan="11" class="empty">无设备</td></tr>';
  } else {
    tbody.innerHTML = data.list.map(d => {
      const lr = d.latest_record;
      return `<tr>
        <td><b>${esc(d.device_code)}</b></td>
        <td>${esc(d.device_name)}</td>
        <td>${esc(d.device_type_name)}</td>
        <td>${esc(d.model_spec)}</td>
        <td>${esc(d.warehouse)}</td>
        <td>${d.rated_speed}</td>
        <td>${lr ? lr.temperature + '℃' : '-'}</td>
        <td>${lr ? lr.speed : '-'}</td>
        <td>${statusTag(d.status)}</td>
        <td class="muted">${d.pos_x}, ${d.pos_z}</td>
        <td class="ops">
          <button class="row-btn" title="编辑" aria-label="编辑" onclick='openEdit(${d.id})'><i data-ico="edit"></i></button>
          ${Auth.isAdmin ? `<button class="row-btn danger" title="删除" aria-label="删除" onclick='delDevice(${d.id})'><i data-ico="trash"></i></button>` : ''}
        </td>
      </tr>`;
    }).join('');
  }
  if (window.applyIcons) applyIcons(tbody);
  renderPagination(document.getElementById('pager'), page, data.total, size, p => { page = p; loadList(); });
}

function openAdd() {
  editingId = null;
  document.getElementById('modal-title').textContent = '新增设备';
  ['d-id', 'd-code', 'd-name', 'd-spec', 'd-maker', 'd-warehouse',
   'd-date', 'd-rated', 'd-remark'].forEach(id => document.getElementById(id).value = '');
  document.getElementById('d-x').value = 0;
  document.getElementById('d-z').value = 0;
  document.getElementById('d-ry').value = 0;
  document.getElementById('d-status').value = 'normal';
  document.getElementById('d-type').selectedIndex = 0;
  document.getElementById('d-code').disabled = false;
  showModal('device-modal');
}

async function openEdit(id) {
  editingId = id;
  const d = await apiGet('/api/devices/' + id);
  document.getElementById('modal-title').textContent = '编辑设备：' + d.device_code;
  document.getElementById('d-id').value = d.id;
  document.getElementById('d-code').value = d.device_code;
  document.getElementById('d-name').value = d.device_name;
  document.getElementById('d-type').value = d.device_type;
  document.getElementById('d-spec').value = d.model_spec;
  document.getElementById('d-maker').value = d.manufacturer;
  document.getElementById('d-warehouse').value = d.warehouse;
  document.getElementById('d-date').value = d.install_date;
  document.getElementById('d-rated').value = d.rated_speed;
  document.getElementById('d-status').value = d.status;
  document.getElementById('d-x').value = d.pos_x;
  document.getElementById('d-z').value = d.pos_z;
  document.getElementById('d-ry').value = d.rotation_y;
  document.getElementById('d-remark').value = d.remark;
  document.getElementById('d-code').disabled = true;
  showModal('device-modal');
}

async function saveDevice() {
  const body = {
    device_code: document.getElementById('d-code').value.trim(),
    device_name: document.getElementById('d-name').value.trim(),
    device_type: document.getElementById('d-type').value,
    model_spec: document.getElementById('d-spec').value.trim(),
    manufacturer: document.getElementById('d-maker').value.trim(),
    warehouse: document.getElementById('d-warehouse').value.trim(),
    install_date: document.getElementById('d-date').value,
    rated_speed: parseFloat(document.getElementById('d-rated').value) || 0,
    status: document.getElementById('d-status').value,
    pos_x: parseFloat(document.getElementById('d-x').value) || 0,
    pos_z: parseFloat(document.getElementById('d-z').value) || 0,
    rotation_y: parseFloat(document.getElementById('d-ry').value) || 0,
    remark: document.getElementById('d-remark').value.trim()
  };
  try {
    if (editingId) {
      await apiPut('/api/devices/' + editingId, body);
      toast('设备信息已更新，三维场景将同步刷新', 'success');
    } else {
      await apiPost('/api/devices', body);
      toast('新设备已创建', 'success');
      page = 1;
    }
    hideModal('device-modal');
    loadList();
  } catch (e) { toast(e.message, 'error'); }
}

async function delDevice(id) {
  if (!confirmBox('删除该设备将同时删除其全部运行记录与告警记录，确定继续？')) return;
  try {
    await apiDel('/api/devices/' + id);
    toast('设备已删除', 'success');
    loadList();
  } catch (e) { toast(e.message, 'error'); }
}

window.addEventListener('load', async () => {
  initLayout();
  if (!Auth.canWrite) document.getElementById('btn-add').style.display = 'none';
  document.getElementById('btn-search').onclick = () => { page = 1; loadList(); };
  document.getElementById('btn-reset').onclick = () => {
    ['f-keyword', 'f-type', 'f-status'].forEach(id => document.getElementById(id).value = '');
    page = 1; loadList();
  };
  document.getElementById('f-keyword').onkeydown = e => { if (e.key === 'Enter') { page = 1; loadList(); } };
  document.getElementById('btn-add').onclick = openAdd;
  document.getElementById('btn-save').onclick = saveDevice;
  try {
    await loadMeta();
    await loadList();
  } catch (e) { toast(e.message, 'error'); }
});
