# -*- coding: utf-8 -*-
"""端到端冒烟测试：登录、业务接口、页面、三维静态资源、响应耗时。"""
import json, sys, time, urllib.request, urllib.error

BASE = 'http://127.0.0.1:5000'
TOKEN = {'v': None}

def req(path, method='GET', data=None, timeout=30, raw=False, auth=True):
    url = BASE + path
    body = json.dumps(data).encode() if data is not None else None
    headers = {}
    if body:
        headers['Content-Type'] = 'application/json'
    if auth and TOKEN['v']:
        headers['Authorization'] = 'Bearer ' + TOKEN['v']
    r = urllib.request.Request(url, data=body, method=method, headers=headers)
    t = time.time()
    with urllib.request.urlopen(r, timeout=timeout) as resp:
        blob = resp.read()
        ms = (time.time() - t) * 1000
        if raw:
            return resp.status, blob, ms
        return resp.status, json.loads(blob.decode('utf-8')), ms

results = []

def check(name, fn, budget=None):
    try:
        st, payload, ms = fn()
        ok = st == 200 and (payload.get('code') == 0 if isinstance(payload, dict) else True)
        results.append((ok, name, '%.0fms' % ms, '' if ok else str(payload)[:100]))
        if budget and ms > budget:
            results.append((False, name + ' 超出耗时预算', '%.0fms' % ms, '> %dms' % budget))
    except urllib.error.HTTPError as e:
        results.append((False, name, '-', 'HTTP %d %s' % (e.code, e.read()[:100])))
    except Exception as e:
        results.append((False, name, '-', repr(e)[:120]))

def expect_status(name, code, fn):
    try:
        fn()
        results.append((False, name, '-', '期望 HTTP %d，实际成功' % code))
    except urllib.error.HTTPError as e:
        results.append((e.code == code, name, '-', 'HTTP %d' % e.code))

def do_login(u, p):
    st, payload, ms = req('/api/auth/login', 'POST', {'username': u, 'password': p}, auth=False)
    if st == 200 and payload.get('code') == 0:
        TOKEN['v'] = payload['data']['token']
    return st, payload, ms

check('登录 admin', lambda: do_login('admin', 'admin123'))
check('当前用户 profile', lambda: req('/api/auth/profile'), 2000)
check('设备列表', lambda: req('/api/devices?page=1&size=10'), 2000)
check('设备字典 meta', lambda: req('/api/devices/meta'))
check('设备全量 all', lambda: req('/api/devices/all'))
check('设备详情', lambda: req('/api/devices/1'))
check('设备运行记录', lambda: req('/api/devices/1/records?limit=30'))
check('运行记录列表', lambda: req('/api/records?page=1&size=10'), 2000)
check('告警列表', lambda: req('/api/alerts?page=1&size=10'), 2000)
check('看板汇总', lambda: req('/api/dashboard/summary'), 2000)
check('看板趋势', lambda: req('/api/dashboard/trend'))
check('看板趋势24h', lambda: req('/api/dashboard/trend?hours=24&buckets=24'))
check('设备温度排行', lambda: req('/api/dashboard/ranking?metric=temperature&limit=5'))
check('设备历史趋势', lambda: req('/api/devices/1/history?hours=6&points=60'))
check('导出运行记录CSV', lambda: req('/api/records/export?device_id=1', raw=True))
check('导出告警记录CSV', lambda: req('/api/alerts/export', raw=True))
check('三维场景数据', lambda: req('/api/dashboard/scene'), 2000)
check('传感系统数据', lambda: req('/api/sensors'), 2000)
check('传感器立即采集', lambda: req('/api/sensors/sample', 'POST', {}), 3000)
check('用户列表', lambda: req('/api/auth/users'))

for p in ['/login', '/viewer', '/dashboard', '/devices', '/records', '/alerts', '/users', '/screen', '/trends', '/sensors']:
    check('页面 %s' % p, lambda p=p: req(p, raw=True), 2000)

assets = ['/static/vendor/three/three.module.js',
          '/static/vendor/three/loaders/GLTFLoader.js',
          '/static/vendor/three/controls/OrbitControls.js',
          '/static/vendor/three/renderers/CSS2DRenderer.js',
          '/static/vendor/three/postprocessing/EffectComposer.js',
          '/static/vendor/three/postprocessing/UnrealBloomPass.js',
          '/static/vendor/three/postprocessing/OutputPass.js',
          '/static/vendor/three/shaders/OutputShader.js',
          '/static/models/belt_conveyor.glb',
          '/static/models/bucket_elevator.glb',
          '/static/models/unloader.glb',
          '/static/js/viewer/main.js',
          '/static/js/screen.js',
          '/static/js/admin/trends.js',
          '/static/js/admin/sensors.js',
          '/static/js/icons.js',
          '/static/vendor/echarts.min.js']
for a in assets:
    check('静态 %s' % a.rsplit('/', 1)[-1], lambda a=a: req(a, raw=True), 3000)

st, scene, ms = req('/api/dashboard/scene')
devs = scene['data']['devices']
print('\n场景设备数=%d  类型=%s  状态=%s  有最新数据=%d' % (
    len(devs), sorted({d['device_type'] for d in devs}),
    sorted({d['status'] for d in devs}),
    sum(1 for d in devs if d.get('latest_record'))))

expect_status('错误密码返回 401', 401,
              lambda: req('/api/auth/login', 'POST', {'username': 'admin', 'password': 'x'}, auth=False))
expect_status('缺少字段返回 400', 400,
              lambda: req('/api/auth/login', 'POST', {'username': 'admin'}, auth=False))
saved = TOKEN['v']; TOKEN['v'] = None
expect_status('未登录访问返回 401', 401, lambda: req('/api/devices'))
TOKEN['v'] = saved

st, p2, _ = req('/api/auth/login', 'POST', {'username': 'viewer1', 'password': 'view123'}, auth=False)
TOKEN['v'] = p2['data']['token']
expect_status('浏览员新增设备返回 403', 403,
              lambda: req('/api/devices', 'POST',
                          {'device_code': 'X-999', 'device_name': '越权测试',
                           'device_type': 'unloader', 'warehouse': '测试区'}))

fails = [r for r in results if not r[0]]
for ok, name, ms, err in results:
    print(('  OK   ' if ok else '  FAIL ') + '%-30s %-9s %s' % (name, ms, err))
print('\n合计 %d 项，通过 %d，失败 %d' % (len(results), len(results) - len(fails), len(fails)))
sys.exit(1 if fails else 0)
