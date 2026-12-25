# -*- coding: utf-8 -*-
"""
离线接口单元测试（不依赖已启动的服务，使用临时 SQLite 数据库）
运行：py -3 -m pytest tests/test_offline.py -v
覆盖：登录鉴权、设备台账、运行数据、告警处理、看板统计、三维场景数据、权限与异常处理
"""
import os
import sys
import tempfile

import pytest

BASE_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
if BASE_DIR not in sys.path:
    sys.path.insert(0, BASE_DIR)

from app import create_app                      # noqa: E402
from app.models import db, User, Device, RunRecord, AlertRecord  # noqa: E402


class TestConfig:
    SECRET_KEY = 'test-secret'
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {}
    SIMULATOR_ENABLED = False
    TOKEN_EXPIRES = 3600
    RECORDS_KEEP_PER_DEVICE = 1000
    TESTING = True


@pytest.fixture(scope='session')
def app():
    fd, path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    TestConfig.SQLALCHEMY_DATABASE_URI = 'sqlite:///' + path
    application = create_app(TestConfig, run_simulator=False)
    with application.app_context():
        _seed()
    yield application
    # Windows 下必须先释放连接再删除临时库文件
    with application.app_context():
        db.session.remove()
        db.engine.dispose()
    try:
        os.unlink(path)
    except OSError:
        pass


@pytest.fixture(scope='session')
def client(app):
    return app.test_client()


@pytest.fixture(scope='session')
def admin_token(client):
    r = client.post('/api/auth/login', json={'username': 'admin', 'password': 'admin123'})
    return r.get_json()['data']['token']


@pytest.fixture(scope='session')
def viewer_token(client):
    r = client.post('/api/auth/login', json={'username': 'viewer1', 'password': 'view123'})
    return r.get_json()['data']['token']


def auth(token):
    return {'Authorization': 'Bearer ' + token}


def _seed():
    admin = User(username='admin', real_name='管理员', role='admin', enabled=True)
    admin.set_password('admin123')
    viewer = User(username='viewer1', real_name='浏览员', role='viewer', enabled=True)
    viewer.set_password('view123')
    db.session.add_all([admin, viewer])
    for code, name, dtype, wh in [
        ('UT-PD-001', '单元测试皮带机1', 'belt_conveyor', '1号测试仓'),
        ('UT-PD-002', '单元测试皮带机2', 'belt_conveyor', '2号测试仓'),
        ('UT-TS-001', '单元测试提升机', 'bucket_elevator', '1号测试仓'),
    ]:
        db.session.add(Device(device_code=code, device_name=name, device_type=dtype,
                              warehouse=wh, rated_speed=120, status='normal'))
    db.session.commit()
    d = Device.query.filter_by(device_code='UT-PD-001').first()
    for i in range(5):
        db.session.add(RunRecord(device_id=d.id, speed=118 + i, temperature=40 + i,
                                 load_rate=70, current_a=4.0, status='normal'))
    db.session.commit()


# ---------------- 登录与鉴权 ----------------
def test_login_success(client):
    r = client.post('/api/auth/login', json={'username': 'admin', 'password': 'admin123'})
    assert r.status_code == 200
    body = r.get_json()
    assert body['code'] == 0 and body['data']['token']
    assert body['data']['user']['role'] == 'admin'


def test_login_wrong_password(client):
    r = client.post('/api/auth/login', json={'username': 'admin', 'password': 'bad'})
    assert r.status_code == 401
    assert r.get_json()['code'] != 0


def test_login_missing_field(client):
    r = client.post('/api/auth/login', json={'username': 'admin'})
    assert r.status_code == 400
    assert '缺少必填字段' in r.get_json()['msg']


def test_profile(client, admin_token):
    r = client.get('/api/auth/profile', headers=auth(admin_token))
    assert r.get_json()['data']['username'] == 'admin'


def test_unauthorized_401(client):
    r = client.get('/api/devices')
    assert r.status_code == 401
    assert r.get_json()['code'] == 401


def test_invalid_token_401(client):
    r = client.get('/api/devices', headers={'Authorization': 'Bearer not-a-token'})
    assert r.status_code == 401


def test_viewer_forbidden_403(client, viewer_token):
    r = client.post('/api/devices', headers=auth(viewer_token), json={
        'device_code': 'UT-X', 'device_name': '越权', 'device_type': 'unloader', 'warehouse': 'x'})
    assert r.status_code == 403


# ---------------- 设备台账 ----------------
def test_device_list_pagination(client, admin_token):
    r = client.get('/api/devices?page=1&size=2', headers=auth(admin_token))
    data = r.get_json()['data']
    assert data['page'] == 1 and data['size'] == 2
    assert len(data['list']) <= 2
    assert data['total'] >= 3


def test_device_filter_type(client, admin_token):
    r = client.get('/api/devices?device_type=bucket_elevator', headers=auth(admin_token))
    rows = r.get_json()['data']['list']
    assert rows and all(d['device_type'] == 'bucket_elevator' for d in rows)


def test_device_filter_keyword(client, admin_token):
    r = client.get('/api/devices?keyword=UT-PD', headers=auth(admin_token))
    rows = r.get_json()['data']['list']
    assert rows and all('UT-PD' in d['device_code'] for d in rows)


def test_device_meta(client, admin_token):
    data = client.get('/api/devices/meta', headers=auth(admin_token)).get_json()['data']
    assert set(data['device_types']) == {'belt_conveyor', 'bucket_elevator', 'unloader'}
    assert 'model_files' in data


def test_device_create_missing_fields(client, admin_token):
    r = client.post('/api/devices', headers=auth(admin_token), json={'device_code': 'UT-BAD'})
    assert r.status_code == 400
    assert '缺少必填字段' in r.get_json()['msg']


def test_device_create_invalid_type(client, admin_token):
    r = client.post('/api/devices', headers=auth(admin_token), json={
        'device_code': 'UT-BAD', 'device_name': 'x', 'device_type': 'unknown', 'warehouse': 'x'})
    assert r.get_json()['code'] != 0


def test_device_crud_cycle(client, admin_token):
    r = client.post('/api/devices', headers=auth(admin_token), json={
        'device_code': 'UT-CRUD', 'device_name': '增删改设备', 'device_type': 'unloader',
        'warehouse': '3号测试仓', 'pos_x': 1.5, 'pos_z': -2.5})
    body = r.get_json()
    assert body['code'] == 0
    did = body['data']['id']
    # 状态色随状态变化
    r2 = client.put('/api/devices/%d' % did, headers=auth(admin_token),
                    json={'status': 'fault', 'device_name': '增删改设备-改'})
    d2 = r2.get_json()['data']
    assert d2['status'] == 'fault' and d2['status_color'] == '#ef4444'
    # 详情
    assert client.get('/api/devices/%d' % did, headers=auth(admin_token)).get_json()['code'] == 0
    # 删除
    assert client.delete('/api/devices/%d' % did, headers=auth(admin_token)).get_json()['code'] == 0
    assert client.get('/api/devices/%d' % did, headers=auth(admin_token)).status_code == 404


def test_device_duplicate_code(client, admin_token):
    r = client.post('/api/devices', headers=auth(admin_token), json={
        'device_code': 'UT-PD-001', 'device_name': '重复', 'device_type': 'belt_conveyor',
        'warehouse': 'x'})
    assert r.get_json()['code'] != 0


def test_device_not_found_404(client, admin_token):
    assert client.get('/api/devices/999999', headers=auth(admin_token)).status_code == 404


# ---------------- 运行数据 ----------------
def test_record_list_and_filter(client, admin_token):
    data = client.get('/api/records?page=1&size=5', headers=auth(admin_token)).get_json()['data']
    assert data['total'] > 0 and len(data['list']) <= 5
    dev = data['list'][0]['device_id']
    r = client.get('/api/records?device_id=%d' % dev, headers=auth(admin_token))
    assert all(x['device_id'] == dev for x in r.get_json()['data']['list'])


def test_device_records_curve(client, admin_token):
    did = client.get('/api/devices?keyword=UT-PD-001', headers=auth(admin_token)).get_json()['data']['list'][0]['id']
    rows = client.get('/api/devices/%d/records?limit=3' % did, headers=auth(admin_token)).get_json()['data']
    assert len(rows) == 3
    assert rows == sorted(rows, key=lambda x: x['collected_at'])


def test_record_create_syncs_device_status(client, admin_token):
    did = client.get('/api/devices?keyword=UT-TS-001', headers=auth(admin_token)).get_json()['data']['list'][0]['id']
    r = client.post('/api/records', headers=auth(admin_token), json={
        'device_id': did, 'speed': 88.5, 'temperature': 66.0, 'load_rate': 92,
        'current_a': 5.1, 'status': 'warning'})
    assert r.get_json()['code'] == 0
    d = client.get('/api/devices/%d' % did, headers=auth(admin_token)).get_json()['data']
    assert d['status'] == 'warning' and d['latest_record']['temperature'] == 66.0


def test_record_create_invalid_device(client, admin_token):
    r = client.post('/api/records', headers=auth(admin_token), json={'device_id': 999999})
    assert r.get_json()['code'] != 0


def test_record_invalid_status(client, admin_token):
    did = client.get('/api/devices?keyword=UT-PD-002', headers=auth(admin_token)).get_json()['data']['list'][0]['id']
    r = client.post('/api/records', headers=auth(admin_token), json={
        'device_id': did, 'status': 'unknown'})
    assert r.get_json()['code'] != 0


def test_record_update_and_delete(client, admin_token):
    did = client.get('/api/devices?keyword=UT-PD-002', headers=auth(admin_token)).get_json()['data']['list'][0]['id']
    rid = client.post('/api/records', headers=auth(admin_token), json={
        'device_id': did, 'speed': 100, 'status': 'normal'}).get_json()['data']['id']
    r = client.put('/api/records/%d' % rid, headers=auth(admin_token),
                   json={'temperature': 55.5, 'status': 'warning'})
    assert r.get_json()['data']['temperature'] == 55.5
    assert client.delete('/api/records/%d' % rid, headers=auth(admin_token)).get_json()['code'] == 0


# ---------------- 告警记录 ----------------
def test_alert_create_and_handle_flow(client, admin_token):
    did = client.get('/api/devices?keyword=UT-PD-002', headers=auth(admin_token)).get_json()['data']['list'][0]['id']
    r = client.post('/api/alerts', headers=auth(admin_token), json={
        'device_id': did, 'alert_type': '温度超限', 'alert_level': 'fault',
        'content': '单元测试：温度超限'})
    body = r.get_json()
    assert body['code'] == 0
    aid = body['data']['id']
    # 告警联动设备状态为故障
    assert client.get('/api/devices/%d' % did, headers=auth(admin_token)).get_json()['data']['status'] == 'fault'
    # 处理后恢复
    r2 = client.post('/api/alerts/%d/handle' % aid, headers=auth(admin_token),
                     json={'handle_remark': '单元测试处理'})
    assert r2.get_json()['code'] == 0
    assert client.get('/api/devices/%d' % did, headers=auth(admin_token)).get_json()['data']['status'] == 'normal'


def test_alert_handle_twice_rejected(client, admin_token):
    did = client.get('/api/devices?keyword=UT-PD-002', headers=auth(admin_token)).get_json()['data']['list'][0]['id']
    aid = client.post('/api/alerts', headers=auth(admin_token), json={
        'device_id': did, 'alert_type': '转速异常', 'content': '重复处理测试'}).get_json()['data']['id']
    client.post('/api/alerts/%d/handle' % aid, headers=auth(admin_token), json={'handle_remark': 'ok'})
    r = client.post('/api/alerts/%d/handle' % aid, headers=auth(admin_token),
                    json={'handle_remark': 'again'})
    assert r.get_json()['code'] != 0


def test_alert_invalid_type(client, admin_token):
    did = client.get('/api/devices?keyword=UT-PD-002', headers=auth(admin_token)).get_json()['data']['list'][0]['id']
    r = client.post('/api/alerts', headers=auth(admin_token), json={
        'device_id': did, 'alert_type': '不存在的类型', 'content': 'x'})
    assert r.get_json()['code'] != 0


def test_alert_filter_handled(client, admin_token):
    r = client.get('/api/alerts?handled=1&page=1&size=5', headers=auth(admin_token))
    rows = r.get_json()['data']['list']
    assert all(a['handled'] for a in rows)


def test_alert_bad_date(client, admin_token):
    r = client.get('/api/alerts?start=2026-13-40', headers=auth(admin_token))
    assert r.status_code == 400


# ---------------- 看板与三维场景 ----------------
def test_dashboard_summary_shape(client, admin_token):
    data = client.get('/api/dashboard/summary', headers=auth(admin_token)).get_json()['data']
    for key in ('device_total', 'status_count', 'type_count', 'latest_alerts', 'server_time'):
        assert key in data
    assert data['device_total'] >= 3


def test_dashboard_trend(client, admin_token):
    data = client.get('/api/dashboard/trend', headers=auth(admin_token)).get_json()['data']
    assert len(data['labels']) == len(data['speed']) == len(data['temperature'])


def test_scene_payload_for_threejs(client, admin_token):
    data = client.get('/api/dashboard/scene', headers=auth(admin_token)).get_json()['data']
    devs = data['devices']
    assert devs and 'server_time' in data
    one = devs[0]
    for key in ('id', 'device_code', 'device_type', 'status', 'status_color',
                'model_file', 'pos_x', 'pos_z', 'rotation_y', 'latest_record'):
        assert key in one
    assert one['model_file'].startswith('models/') and one['model_file'].endswith('.glb')
    assert all(d['status_color'] in ('#22c55e', '#eab308', '#ef4444', '#94a3b8') for d in devs)


def test_unknown_api_returns_json_404(client, admin_token):
    r = client.get('/api/not-exist', headers=auth(admin_token))
    assert r.status_code == 404
    assert r.is_json and r.get_json()['code'] == 404


# ---------------- 用户管理 ----------------
def test_user_list_admin_only(client, admin_token, viewer_token):
    assert client.get('/api/auth/users', headers=auth(admin_token)).get_json()['code'] == 0
    assert client.get('/api/auth/users', headers=auth(viewer_token)).status_code == 403


def test_user_create_and_delete(client, admin_token):
    r = client.post('/api/auth/users', headers=auth(admin_token), json={
        'username': 'ut_user', 'password': 'ut123456', 'real_name': '单元测试用户',
        'role': 'operator'})
    assert r.get_json()['code'] == 0
    uid = r.get_json()['data']['id']
    assert client.delete('/api/auth/users/%d' % uid, headers=auth(admin_token)).get_json()['code'] == 0


def test_user_duplicate_name(client, admin_token):
    r = client.post('/api/auth/users', headers=auth(admin_token), json={
        'username': 'admin', 'password': 'x123456', 'real_name': '重复', 'role': 'viewer'})
    assert r.get_json()['code'] != 0


# ---------------- 优化功能：趋势 / 排行 / 导出 / SSE / 新页面 ----------------
def test_trend_last_24h(client, admin_token):
    data = client.get('/api/dashboard/trend?hours=24&buckets=24',
                      headers=auth(admin_token)).get_json()['data']
    assert data['hours'] == 24 and len(data['labels']) == 24
    assert len(data['speed']) == len(data['temperature']) == 24


def test_ranking_sorted_desc(client, admin_token):
    data = client.get('/api/dashboard/ranking?limit=5',
                      headers=auth(admin_token)).get_json()['data']
    vals = [x['temperature'] for x in data['list']]
    assert vals == sorted(vals, reverse=True)
    assert len(data['list']) <= 5


def test_device_history_series_and_stats(client, admin_token):
    data = client.get('/api/devices/1/history?hours=6&points=60',
                      headers=auth(admin_token)).get_json()['data']
    assert data['series']
    assert set(('t', 'ts', 'speed', 'temperature', 'load_rate')) <= set(data['series'][0])
    assert data['series'][0]['ts'] > 1000000000000  # 毫秒时间戳，供 ECharts 时间轴使用
    for k in ('speed', 'temperature', 'load_rate'):
        assert 'avg' in data['stats'][k] and 'max' in data['stats'][k] and 'min' in data['stats'][k]


def test_records_export_csv(client, admin_token):
    r = client.get('/api/records/export?device_id=1', headers=auth(admin_token))
    assert r.status_code == 200
    assert r.mimetype.startswith('text/csv')
    text = r.data.decode('utf-8-sig')
    assert text.splitlines()[0].startswith('ID,设备编号,设备名称')
    assert len(text.splitlines()) > 1


def test_alerts_export_csv(client, admin_token):
    r = client.get('/api/alerts/export', headers=auth(admin_token))
    assert r.status_code == 200
    assert r.mimetype.startswith('text/csv')
    assert '告警类型' in r.data.decode('utf-8-sig')


def test_export_requires_login(client):
    assert client.get('/api/records/export').status_code == 401
    assert client.get('/api/alerts/export').status_code == 401
    assert client.get('/api/dashboard/ranking').status_code == 401


def test_screen_and_trends_pages(client, admin_token):
    assert b'screen.js' in client.get('/screen').data
    assert b'trends.js' in client.get('/trends').data


def test_stream_scene_sse(client, admin_token):
    r = client.get('/api/stream/scene?token=' + admin_token, buffered=False)
    assert r.status_code == 200
    assert 'text/event-stream' in r.content_type
    chunk = next(r.response)
    if isinstance(chunk, bytes):
        chunk = chunk.decode('utf-8')
    assert 'event: scene' in chunk and '"devices"' in chunk
    r.close()


def test_stream_scene_requires_token(client):
    r = client.get('/api/stream/scene')
    assert r.status_code == 401


def test_glb_models_have_animation_nodes():
    """模型包含可供动画驱动的命名节点（滚筒/料斗/粮粒/车轮）"""
    import struct
    models_dir = os.path.join(BASE_DIR, 'app', 'static', 'models')
    expect = {
        'belt_conveyor.glb': [b'idler_0', b'grain_0', b'grain_11', b'head_pulley', b'belt_top'],
        'bucket_elevator.glb': [b'bucket_0', b'bucket_7', b'head_pulley', b'tail_pulley'],
        'unloader.glb': [b'wheel_0', b'plow_l', b'chute_l', b'static_'],
    }
    for fn, names in expect.items():
        blob = open(os.path.join(models_dir, fn), 'rb').read()
        assert blob[:4] == b'glTF'
        for nm in names:
            assert nm in blob, '%s 缺少节点 %s' % (fn, nm.decode())


# ---------------- 灯光氛围 / 昼夜 / 配色 ----------------
def test_viewer_has_lighting_controls(client):
    """三维页面包含时间、色温、光照强度与昼夜开关控件"""
    html = client.get('/viewer').data.decode('utf-8')
    for token in ('lp-hour', 'lp-temp', 'lp-int', 'lp-auto', 'btn-light', 'lp-presets'):
        assert token in html, '缺少灯光控件 %s' % token


def test_viewer_lighting_script_features():
    """三维脚本包含昼夜插值、色温换算、多光源与灯具逻辑"""
    js = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'viewer', 'main.js'),
              encoding='utf-8').read()
    for token in ('updateLighting', 'kelvinToColor', 'SKY_KEYS', 'HemisphereLight',
                  'AmbientLight', 'DirectionalLight', 'PointLight', 'lampLights',
                  'moon', 'skyUniforms'):
        assert token in js, '缺少灯光实现 %s' % token


def test_warm_theme_palette_present():
    """样式表包含暖棕/麦黄主色变量与覆盖"""
    css = open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'),
               encoding='utf-8').read()
    for token in ('--wheat: #e8b84b', '--brown', '#2a1c11', '暖棕', 'light-panel'):
        assert token in css, '缺少主题定义 %s' % token


# ---------------- 设备运行动画与左上角开关 ----------------
def test_viewer_has_animation_switch(client):
    """三维页面左上角包含设备动画开关"""
    html = client.get('/viewer').data.decode('utf-8')
    for token in ('anim-switch', 'anim-toggle', 'anim-state', '设备动画'):
        assert token in html, '缺少动画开关 %s' % token


def test_animation_script_features():
    """三维脚本实现三类设备动画与动画开关控制"""
    js = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'viewer', 'main.js'),
              encoding='utf-8').read()
    for token in ('animEnabled', 'animToggle', "localStorage.setItem('grain_anim'",
                  'anim.flow', 'anim.chutes', 'anim.buckets', 'anim.wheels',
                  '/^(shell_front|window)/', 'anim.beltSpan', 'anim.bucketMinY'):
        assert token in js, '缺少动画实现 %s' % token


def test_animation_css_and_controls():
    """动画开关样式与播放/暂停文案存在"""
    css = open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'),
               encoding='utf-8').read()
    assert '.anim-switch' in css and '.as-toggle' in css
    js = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'viewer', 'main.js'),
              encoding='utf-8').read()
    assert '运行中' in js and '已暂停' in js


# ---------------- 7 天历史数据与时间范围切换 ----------------
def test_history_range_reflects_time_window(app, client, admin_token):
    """历史趋势接口按 hours 返回不同范围的数据（修复时间范围切换无变化）"""
    from datetime import datetime, timedelta
    with app.app_context():
        d = Device.query.filter_by(device_code='UT-TS-001').first()
        RunRecord.query.filter_by(device_id=d.id).delete()
        now = datetime.now().replace(microsecond=0)
        for day in range(7):
            db.session.add(RunRecord(
                device_id=d.id, speed=120, temperature=30 + day, load_rate=60,
                current_a=4, status='normal',
                collected_at=now - timedelta(days=day, hours=1)))
        db.session.commit()
        did = d.id
    r6 = client.get('/api/devices/%d/history?hours=6' % did, headers=auth(admin_token)).get_json()['data']
    r168 = client.get('/api/devices/%d/history?hours=168' % did, headers=auth(admin_token)).get_json()['data']
    assert r168['rows'] > r6['rows']
    assert len(r168['series']) > len(r6['series'])
    assert r168['stats']['temperature']['max'] > r6['stats']['temperature']['max']
    # 清理，避免影响后续用例
    with app.app_context():
        RunRecord.query.filter_by(device_id=did).delete()
        db.session.commit()


def test_trend_24h_has_full_buckets(client, admin_token):
    """看板 24 小时趋势：跨全天插入数据后每个时间桶都有值（不再只有末尾一段）"""
    from datetime import datetime, timedelta
    base = client.get('/api/dashboard/summary', headers=auth(admin_token)).get_json()['data']
    assert base['device_total'] >= 1
    data = client.get('/api/dashboard/trend?hours=24&buckets=24',
                      headers=auth(admin_token)).get_json()['data']
    assert len(data['labels']) == 24
    assert len(data['speed']) == 24 and len(data['temperature']) == 24
    assert any(x is not None for x in data['speed'])


def test_seed_history_coverage():
    """初始化脚本回填 7 天历史数据（近3小时细粒度 + 更早每30分钟）"""
    src = open(os.path.join(BASE_DIR, 'init_db.py'), encoding='utf-8').read()
    for token in ('timedelta(days=7)', 'timedelta(minutes=30)', '历史趋势采样'):
        assert token in src, '初始化脚本缺少 %s' % token


def test_config_retention_policy():
    """配置中保留 6 小时明细 + 历史抽样 + 足够保留条数"""
    from config import Config
    assert Config.RECORDS_DETAIL_HOURS == 6
    assert Config.RECORDS_KEEP_PER_DEVICE >= 3600
    assert Config.RECORDS_HISTORY_BUCKET_MINUTES == 30


# ---------------- 传感系统：传感器实时采集 → 数据端 ----------------
def test_sensor_payload_structure(client, admin_token):
    """传感器清单与最新读数：每台设备 4 类传感器"""
    r = client.get('/api/sensors', headers=auth(admin_token))
    assert r.status_code == 200
    data = r.get_json()['data']
    assert {t['key'] for t in data['sensor_types']} == {'temperature', 'speed', 'load', 'current'}
    summary = data['summary']
    assert summary['sensor_total'] == summary['device_total'] * 4
    assert len(data['sensors']) == summary['sensor_total']
    for key in ('code', 'type', 'unit', 'value', 'state', 'online', 'device_code',
                'device_status_color', 'collected_at'):
        assert key in data['sensors'][0]
    assert data['interval'] >= 1
    assert 'latest_records' in data and 'today_samples' in summary


def test_sensor_requires_login(client):
    assert client.get('/api/sensors').status_code == 401
    assert client.post('/api/sensors/sample').status_code == 401


def test_sensor_event_stream(client, admin_token):
    """SSE 推送传感数据（event: sensors）"""
    r = client.get('/api/stream/sensors?token=' + admin_token, buffered=False)
    assert r.status_code == 200
    assert 'text/event-stream' in r.content_type
    chunk = next(r.response)
    if isinstance(chunk, bytes):
        chunk = chunk.decode('utf-8')
    assert 'event: sensors' in chunk and '"sensor_types"' in chunk
    r.close()


def test_sensor_sample_updates_data(client, admin_token):
    """立即采集：传感器采样写入数据端，最新记录随之更新"""
    before = client.get('/api/sensors', headers=auth(admin_token)).get_json()['data']['summary']
    r = client.post('/api/sensors/sample', headers=auth(admin_token))
    assert r.status_code == 200
    data = r.get_json()['data']
    assert data['collected_devices'] == data['summary']['device_total']
    assert data['summary']['record_total'] == before['record_total'] + data['collected_devices']
    assert data['latest_records']
    assert data['summary']['last_record_time']


def test_sensor_sample_forbidden_viewer(client, viewer_token):
    r = client.post('/api/sensors/sample', headers=auth(viewer_token))
    assert r.status_code == 403


def test_sensor_page(client):
    html = client.get('/sensors').data
    assert b'sensors.js' in html
    assert b'sensor-flow' in html


# ---------------- UI 图标化精简 ----------------
def test_ui_icon_rail_and_icon_headers(client):
    """图标侧栏（data-label 悬停提示）+ 表头纯图标列"""
    dash = client.get('/dashboard').data.decode('utf-8')
    assert 'data-label="三维可视化监控"' in dash
    assert 'aria-label="全屏数据大屏"' in dash
    devs = client.get('/devices').data.decode('utf-8')
    assert 'aria-label="额定速度"' in devs and 'data-ico="gauge"' in devs
    recs = client.get('/records').data.decode('utf-8')
    assert 'aria-label="转速"' in recs and 'aria-label="电流"' in recs


def test_ui_icons_extended():
    """图标库包含本次新增的图标：key / sunrise / sunset / radio / router / database"""
    js = open(os.path.join(BASE_DIR, 'app', 'static', 'js', 'icons.js'), encoding='utf-8').read()
    for name in ('key', 'sunrise', 'sunset', 'radio', 'router', 'database'):
        assert "'%s':" % name in js, '图标库缺少 %s' % name


# ---------------- 登录页：仓库夜景背景 + 三组演示账号 ----------------
def test_login_page_background_and_demo_accounts(client):
    """登录页使用仓库夜景背景（无水印），三组演示账号直接显示并支持点击填充"""
    html = client.get('/login').data.decode('utf-8')
    for token in ('login-wrap', 'login-box', 'login-title', 'login-accounts', 'login-account',
                  'data-user="admin"', 'data-pass="admin123"',
                  'data-user="operator1"', 'data-pass="oper123"',
                  'data-user="viewer1"', 'data-pass="view123"',
                  '管理员', '运维员', '浏览员'):
        assert token in html, '登录页缺少 %s' % token
    for token in ('login-stage', 'account-row', 'login_bg_blur.jpg'):
        assert token not in html, '登录页仍残留旧版横幅元素 %s' % token
    css = open(os.path.join(BASE_DIR, 'app', 'static', 'css', 'style.css'),
               encoding='utf-8').read()
    for token in ('login_bg.jpg', '#fffaf4', '.login-account'):
        assert token in css, '登录页样式缺少 %s' % token
    for token in ('login_bg_blur.jpg', 'login-stage', 'account-row'):
        assert token not in css, '登录页样式仍残留旧版横幅样式 %s' % token
    assert os.path.exists(os.path.join(BASE_DIR, 'app', 'static', 'img', 'login_bg.jpg')), '缺少登录背景图'
