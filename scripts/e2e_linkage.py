# -*- coding: utf-8 -*-
"""
三维场景联动联调脚本（需先启动系统）
演示并验证：后台修改设备状态 -> 三维场景接口状态与颜色同步变化 -> 恢复原状
运行：py -3 scripts/e2e_linkage.py
"""
import json
import sys
import time
import urllib.error
import urllib.request

BASE = 'http://127.0.0.1:5000'
TOKEN = None


def call(path, method='GET', body=None, timeout=20):
    headers = {}
    raw = None
    if body is not None:
        raw = json.dumps(body).encode()
        headers['Content-Type'] = 'application/json'
    if TOKEN:
        headers['Authorization'] = 'Bearer ' + TOKEN
    req = urllib.request.Request(BASE + path, data=raw, method=method, headers=headers)
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return json.loads(resp.read().decode('utf-8'))


def login():
    global TOKEN
    data = call('/api/auth/login', 'POST', {'username': 'admin', 'password': 'admin123'})
    TOKEN = data['data']['token']
    print('登录成功：%s（%s）' % (data['data']['user']['real_name'], data['data']['user']['role_name']))


def scene_device(device_id):
    scene = call('/api/dashboard/scene')
    for d in scene['data']['devices']:
        if d['id'] == device_id:
            return d
    return None


def main():
    login()
    devices = call('/api/devices?page=1&size=100')['data']['list']
    target = devices[0]
    did, code = target['id'], target['device_code']
    original = target['status']
    print('演示设备：%s %s，初始状态=%s' % (code, target['device_name'], original))

    ok = True
    for status, color, name in [('warning', '#eab308', '预警'), ('fault', '#ef4444', '故障'),
                                ('normal', '#22c55e', '正常')]:
        call('/api/devices/%d' % did, 'PUT', {'status': status})
        time.sleep(0.2)
        dev = scene_device(did)
        matched = dev['status'] == status and dev['status_color'] == color
        ok = ok and matched
        print('  后台改为 %-6s -> 三维场景接口 status=%s, color=%s  %s' % (
            name, dev['status'], dev['status_color'], '✓' if matched else '✗'))

    # 恢复
    call('/api/devices/%d' % did, 'PUT', {'status': original})
    print('已恢复原状态：%s' % original)

    # 设备台账变更（新增 -> 场景出现 -> 删除 -> 场景消失）
    created = call('/api/devices', 'POST', {
        'device_code': 'E2E-TMP', 'device_name': '联调临时设备', 'device_type': 'unloader',
        'warehouse': '联调测试区', 'pos_x': 5, 'pos_z': 5})['data']
    time.sleep(0.2)
    in_scene = scene_device(created['id']) is not None
    call('/api/devices/%d' % created['id'], 'DELETE')
    time.sleep(0.2)
    gone = scene_device(created['id']) is None
    print('  新增设备后出现在场景中：%s；删除后从场景消失：%s' % ('✓' if in_scene else '✗', '✓' if gone else '✗'))
    ok = ok and in_scene and gone

    print('\n结论：%s' % ('后台数据与三维场景联动正常' if ok else '联动存在异常'))
    return 0 if ok else 1


if __name__ == '__main__':
    sys.exit(main())
