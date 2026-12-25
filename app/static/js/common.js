/* ================= 前端公共库：鉴权、请求、UI 工具 ================= */

const Auth = {
  tokenKey: 'grain_token',
  userKey: 'grain_user',
  get token() { return localStorage.getItem(this.tokenKey) || ''; },
  get user() { try { return JSON.parse(localStorage.getItem(this.userKey) || 'null'); } catch (e) { return null; } },
  set(token, user) {
    localStorage.setItem(this.tokenKey, token);
    localStorage.setItem(this.userKey, JSON.stringify(user));
  },
  clear() { localStorage.removeItem(this.tokenKey); localStorage.removeItem(this.userKey); },
  get isLogin() { return !!this.token; },
  get role() { return (this.user && this.user.role) || ''; },
  get canWrite() { return ['admin', 'operator'].includes(this.role); },
  get isAdmin() { return this.role === 'admin'; },
  /** 页面级登录守卫，未登录跳转登录页 */
  guard() {
    if (!this.isLogin) { location.href = '/login'; return false; }
    return true;
  },
  logout() { this.clear(); location.href = '/login'; }
};
// const 声明不会自动挂到 window，三维场景模块脚本需要通过 window.Auth 访问
window.Auth = Auth;

/** 统一 API 请求：自动携带 token、解包 code、401 跳登录 */
async function api(method, url, body) {
  // cache: 'no-store' 确保历史趋势等查询参数变化后一定能拿到最新结果
  const opt = { method, headers: { 'Authorization': 'Bearer ' + Auth.token }, cache: 'no-store' };
  if (body !== undefined) {
    opt.headers['Content-Type'] = 'application/json';
    opt.body = JSON.stringify(body);
  }
  let resp;
  try {
    resp = await fetch(url, opt);
  } catch (e) {
    throw new Error('网络异常，无法连接服务器');
  }
  if (resp.status === 401) {
    Auth.clear();
    location.href = '/login';
    throw new Error('登录已过期');
  }
  let json;
  try { json = await resp.json(); } catch (e) { throw new Error('服务器响应格式错误'); }
  if (json.code !== 0) throw new Error(json.msg || '请求失败');
  return json.data;
}
const apiGet = (url) => api('GET', url);
const apiPost = (url, body) => api('POST', url, body);
const apiPut = (url, body) => api('PUT', url, body);
const apiDel = (url) => api('DELETE', url);

/* ---------------- Toast 轻提示 ---------------- */
function toast(msg, type = 'success', ms = 2200) {
  let box = document.getElementById('toast');
  if (!box) { box = document.createElement('div'); box.id = 'toast'; document.body.appendChild(box); }
  const el = document.createElement('div');
  el.className = 'toast-item toast-' + type;
  el.textContent = msg;
  box.appendChild(el);
  setTimeout(() => el.remove(), ms);
}

/* ---------------- 弹窗 ---------------- */
function showModal(id) { document.getElementById(id).classList.add('show'); }
function hideModal(id) { document.getElementById(id).classList.remove('show'); }
function confirmBox(msg) { return window.confirm(msg); }

/* ---------------- 数据格式化 ---------------- */
function esc(s) {
  return String(s == null ? '' : s).replace(/[&<>"']/g, c =>
    ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
}
const STATUS_TAG = {
  normal: '<span class="tag tag-normal"><i data-ico="check-circle"></i>正常</span>',
  warning: '<span class="tag tag-warning"><i data-ico="alert-triangle"></i>预警</span>',
  fault: '<span class="tag tag-fault"><i data-ico="alert-circle"></i>故障</span>',
  stopped: '<span class="tag tag-stopped"><i data-ico="stop"></i>停机</span>'
};
function statusTag(s) { return STATUS_TAG[s] || esc(s); }

/** 通用分页渲染（图标按钮，减少文字） */
function renderPagination(container, page, total, size, onJump) {
  const pages = Math.max(Math.ceil(total / size), 1);
  container.innerHTML =
    `<span class="muted">共 ${total} 条</span>` +
    `<button class="icon-btn pg-btn" ${page <= 1 ? 'disabled' : ''} data-p="${page - 1}" title="上一页" aria-label="上一页"><i data-ico="chevron-left"></i></button>` +
    `<span class="pg-num">${page} / ${pages}</span>` +
    `<button class="icon-btn pg-btn" ${page >= pages ? 'disabled' : ''} data-p="${page + 1}" title="下一页" aria-label="下一页"><i data-ico="chevron-right"></i></button>`;
  container.querySelectorAll('button[data-p]').forEach(b => b.onclick = () => onJump(parseInt(b.dataset.p)));
  if (window.applyIcons) applyIcons(container);
}

/** 查询参数拼接 */
function qs(params) {
  const usp = new URLSearchParams();
  Object.entries(params).forEach(([k, v]) => { if (v !== '' && v !== null && v !== undefined) usp.append(k, v); });
  const s = usp.toString();
  return s ? '?' + s : '';
}

/** 填充顶栏用户信息、退出事件（后台页面调用） */
function initLayout() {
  if (!Auth.guard()) return;
  const u = Auth.user;
  const nameEl = document.getElementById('top-username');
  const roleEl = document.getElementById('top-role');
  if (nameEl) nameEl.textContent = u.real_name;
  if (roleEl) roleEl.textContent = u.role_name;
  // 浏览员隐藏用户管理入口
  document.querySelectorAll('[data-roles]').forEach(el => {
    const allow = el.dataset.roles.split(',');
    if (!allow.includes(Auth.role)) el.style.display = 'none';
  });
  const btnLogout = document.getElementById('btn-logout');
  if (btnLogout) btnLogout.onclick = () => { if (confirmBox('确定退出登录？')) Auth.logout(); };
}
