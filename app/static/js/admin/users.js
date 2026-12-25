/* 用户权限管理：新增、编辑、启停用、重置密码、删除（仅管理员可进入本页） */
let editingId = null;

async function loadList() {
  const list = await apiGet('/api/auth/users');
  document.getElementById('tbody').innerHTML = list.length ? list.map(u => `
    <tr>
      <td>${u.id}</td>
      <td><b>${esc(u.username)}</b></td>
      <td>${esc(u.real_name)}</td>
      <td><span class="role-badge">${esc(u.role_name)}</span></td>
      <td>${esc(u.phone) || '<span class="muted">—</span>'}</td>
      <td>${u.enabled ? '<span class="tag tag-normal">启用</span>' : '<span class="tag tag-stopped">禁用</span>'}</td>
      <td class="muted">${u.created_at}</td>
      <td class="ops">
        <button class="row-btn" title="编辑" aria-label="编辑" onclick='openEdit(${JSON.stringify(u).replace(/'/g, "&#39;")})'><i data-ico="edit"></i></button>
        <button class="row-btn danger" title="删除" aria-label="删除" onclick='delUser(${u.id})'><i data-ico="trash"></i></button>
      </td>
    </tr>`).join('') : '<tr><td colspan="8" class="empty">暂无用户</td></tr>';
  if (window.applyIcons) applyIcons(document.getElementById('tbody'));
}

function openAdd() {
  editingId = null;
  document.getElementById('modal-title').textContent = '新增用户';
  ['u-id', 'u-username', 'u-realname', 'u-phone', 'u-password'].forEach(i => document.getElementById(i).value = '');
  document.getElementById('u-username').disabled = false;
  document.getElementById('pwd-label').textContent = '初始密码 *';
  document.getElementById('u-role').value = 'viewer';
  document.getElementById('u-enabled').value = '1';
  showModal('user-modal');
}

function openEdit(u) {
  editingId = u.id;
  document.getElementById('modal-title').textContent = '编辑用户：' + u.username;
  document.getElementById('u-id').value = u.id;
  document.getElementById('u-username').value = u.username;
  document.getElementById('u-username').disabled = true;
  document.getElementById('u-realname').value = u.real_name;
  document.getElementById('u-role').value = u.role;
  document.getElementById('u-phone').value = u.phone;
  document.getElementById('u-enabled').value = u.enabled ? '1' : '0';
  document.getElementById('u-password').value = '';
  document.getElementById('pwd-label').textContent = '重置密码（留空不修改）';
  showModal('user-modal');
}

async function saveUser() {
  const username = document.getElementById('u-username').value.trim();
  const realname = document.getElementById('u-realname').value.trim();
  const password = document.getElementById('u-password').value;
  const body = {
    real_name: realname,
    role: document.getElementById('u-role').value,
    phone: document.getElementById('u-phone').value.trim(),
    enabled: document.getElementById('u-enabled').value === '1'
  };
  if (!username || !realname) return toast('账号和姓名不能为空', 'error');
  if (!editingId && !password) return toast('请设置初始密码', 'error');
  if (password && password.length < 6) return toast('密码长度不能少于6位', 'error');
  if (password) body.password = password;
  try {
    if (editingId) {
      await apiPut('/api/auth/users/' + editingId, body);
      toast('用户信息已更新', 'success');
    } else {
      body.username = username;
      await apiPost('/api/auth/users', body);
      toast('用户创建成功', 'success');
    }
    hideModal('user-modal');
    loadList();
  } catch (e) { toast(e.message, 'error'); }
}

async function delUser(id) {
  if (!confirmBox('确定删除该用户？该操作不可恢复。')) return;
  try { await apiDel('/api/auth/users/' + id); toast('用户已删除', 'success'); loadList(); }
  catch (e) { toast(e.message, 'error'); }
}

window.addEventListener('load', async () => {
  initLayout();
  if (!Auth.isAdmin) { toast('仅管理员可访问用户管理', 'error'); setTimeout(() => location.href = '/dashboard', 800); return; }
  document.getElementById('btn-add').onclick = openAdd;
  document.getElementById('btn-save').onclick = saveUser;
  try { await loadList(); } catch (e) { toast(e.message, 'error'); }
});
