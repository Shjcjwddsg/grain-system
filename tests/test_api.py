# -*- coding: utf-8 -*-
"""
pytest 接口自动化测试
运行方式：py -3 pytest tests/ -v
测试范围：登录认证、设备CRUD、运行数据、告警处理、权限控制、统计接口
"""
import pytest
import requests

BASE = "http://127.0.0.1:5000"
HEADERS = {}


@pytest.fixture(scope="session", autouse=True)
def login():
    """测试前置：管理员登录"""
    r = requests.post(BASE + "/api/auth/login",
                      json={"username": "admin", "password": "admin123"})
    assert r.status_code == 200
    assert r.json()["code"] == 0
    HEADERS["Authorization"] = "Bearer " + r.json()["data"]["token"]
    yield
    # 测试结束后清理本次用例创建的 TEST-* 设备，保证演示数据集干净
    try:
        r = requests.get(BASE + "/api/devices?keyword=TEST-&size=200", headers=HEADERS)
        for d in r.json()["data"]["list"]:
            if d["device_code"].startswith("TEST-"):
                requests.delete(BASE + "/api/devices/%d" % d["id"], headers=HEADERS)
    except Exception:
        pass


def test_login_success():
    r = requests.post(BASE + "/api/auth/login",
                      json={"username": "admin", "password": "admin123"})
    assert r.status_code == 200
    assert r.json()["code"] == 0
    assert "token" in r.json()["data"]


def test_login_wrong_password():
    r = requests.post(BASE + "/api/auth/login",
                      json={"username": "admin", "password": "wrong"})
    assert r.json()["code"] != 0


def test_login_missing_field():
    r = requests.post(BASE + "/api/auth/login", json={"username": "admin"})
    assert r.json()["code"] != 0


def test_devices_list():
    r = requests.get(BASE + "/api/devices?page=1&size=12", headers=HEADERS)
    assert r.status_code == 200
    assert r.json()["data"]["total"] >= 12


def test_devices_filter_by_type():
    r = requests.get(BASE + "/api/devices?device_type=belt_conveyor", headers=HEADERS)
    assert r.json()["code"] == 0
    assert all(d["device_type"] == "belt_conveyor" for d in r.json()["data"]["list"])


def test_devices_filter_by_status():
    r = requests.get(BASE + "/api/devices?status=fault", headers=HEADERS)
    assert r.json()["code"] == 0
    assert all(d["status"] == "fault" for d in r.json()["data"]["list"])


def test_device_detail():
    r = requests.get(BASE + "/api/devices/1", headers=HEADERS)
    assert r.json()["code"] == 0
    d = r.json()["data"]
    assert d["id"] == 1
    assert "device_code" in d


def test_device_detail_not_found():
    r = requests.get(BASE + "/api/devices/9999", headers=HEADERS)
    assert r.status_code == 404


def test_device_create_update_delete():
    # 新增
    r = requests.post(BASE + "/api/devices", headers=HEADERS, json={
        "device_code": "TEST-001", "device_name": "测试输送机",
        "device_type": "belt_conveyor", "warehouse": "测试仓",
        "model_spec": "TEST-B800", "rated_speed": 120,
        "pos_x": 0, "pos_z": 20, "status": "normal"
    })
    assert r.json()["code"] == 0
    did = r.json()["data"]["id"]
    # 修改
    r = requests.put(BASE + f"/api/devices/{did}", headers=HEADERS, json={
        "device_name": "测试输送机-改", "status": "warning"
    })
    assert r.json()["code"] == 0
    assert r.json()["data"]["status"] == "warning"
    # 删除
    r = requests.delete(BASE + f"/api/devices/{did}", headers=HEADERS)
    assert r.json()["code"] == 0
    # 确认已删
    r = requests.get(BASE + f"/api/devices/{did}", headers=HEADERS)
    assert r.status_code == 404


def test_device_duplicate_code():
    r = requests.post(BASE + "/api/devices", headers=HEADERS, json={
        "device_code": "PD-001", "device_name": "重复编号",
        "device_type": "belt_conveyor", "warehouse": "测试仓"
    })
    assert r.json()["code"] != 0


def test_records_list():
    r = requests.get(BASE + "/api/records?page=1&size=10", headers=HEADERS)
    assert r.json()["code"] == 0
    assert r.json()["data"]["total"] > 0


def _create_stopped_device(code):
    """创建一台停机状态的测试设备（模拟器不会改动停机设备，保证测试确定性）。
    重复执行测试时先清理同名设备，避免编号冲突。"""
    r = requests.get(BASE + "/api/devices", headers=HEADERS,
                     params={"keyword": code, "size": 50})
    for d in r.json()["data"]["list"]:
        if d["device_code"] == code:
            requests.delete(BASE + f"/api/devices/{d['id']}", headers=HEADERS)
    r = requests.post(BASE + "/api/devices", headers=HEADERS, json={
        "device_code": code, "device_name": "测试专用停机设备",
        "device_type": "belt_conveyor", "warehouse": "测试仓",
        "pos_x": 0, "pos_z": 25, "status": "stopped"
    })
    assert r.json()["code"] == 0
    return r.json()["data"]["id"]


def test_records_create():
    did = _create_stopped_device("TEST-REC-001")
    r = requests.post(BASE + "/api/records", headers=HEADERS, json={
        "device_id": did, "speed": 120.5, "temperature": 42.0,
        "load_rate": 75.0, "current_a": 4.2, "status": "normal"
    })
    assert r.status_code == 200
    assert r.json()["code"] == 0
    # 验证设备状态联动
    r2 = requests.get(BASE + f"/api/devices/{did}", headers=HEADERS)
    assert r2.json()["data"]["status"] == "normal"


def test_records_invalid_device():
    r = requests.post(BASE + "/api/records", headers=HEADERS, json={
        "device_id": 9999, "speed": 100
    })
    assert r.json()["code"] != 0


def test_alerts_list():
    r = requests.get(BASE + "/api/alerts?page=1&size=10", headers=HEADERS)
    assert r.json()["code"] == 0


def test_alerts_create_and_handle():
    # 使用专用停机设备，避免种子数据/模拟器产生的未处理告警干扰断言
    did = _create_stopped_device("TEST-ALM-001")
    # 登记告警
    r = requests.post(BASE + "/api/alerts", headers=HEADERS, json={
        "device_id": did, "alert_type": "温度超限",
        "alert_level": "warning", "content": "测试告警：电机温度偏高"
    })
    assert r.json()["code"] == 0
    aid = r.json()["data"]["id"]
    # 设备应变为预警
    r2 = requests.get(BASE + f"/api/devices/{did}", headers=HEADERS)
    assert r2.json()["data"]["status"] == "warning"
    # 处理告警
    r3 = requests.post(BASE + f"/api/alerts/{aid}/handle", headers=HEADERS,
                       json={"handle_remark": "测试处理：现场复位"})
    assert r3.json()["code"] == 0
    # 若无其他未处理告警，设备恢复绿色
    r4 = requests.get(BASE + f"/api/devices/{did}", headers=HEADERS)
    assert r4.json()["data"]["status"] == "normal"


def test_dashboard_summary():
    r = requests.get(BASE + "/api/dashboard/summary", headers=HEADERS)
    assert r.json()["code"] == 0
    data = r.json()["data"]
    assert data["device_total"] >= 12
    assert "status_count" in data


def test_dashboard_scene():
    r = requests.get(BASE + "/api/dashboard/scene", headers=HEADERS)
    assert r.json()["code"] == 0
    assert len(r.json()["data"]["devices"]) >= 12


def test_unauthorized_access():
    r = requests.get(BASE + "/api/devices")
    assert r.status_code == 401


def test_no_admin_delete_device():
    # 用 viewer1 登录（只读角色）
    r = requests.post(BASE + "/api/auth/login",
                      json={"username": "viewer1", "password": "view123"})
    token = r.json()["data"]["token"]
    h = {"Authorization": "Bearer " + token}
    r2 = requests.delete(BASE + "/api/devices/1", headers=h)
    assert r2.status_code == 403


def test_no_admin_create_device():
    r = requests.post(BASE + "/api/auth/login",
                      json={"username": "viewer1", "password": "view123"})
    token = r.json()["data"]["token"]
    h = {"Authorization": "Bearer " + token}
    r2 = requests.post(BASE + "/api/devices", headers=h, json={
        "device_code": "X-001", "device_name": "越权测试",
        "device_type": "belt_conveyor", "warehouse": "测试"
    })
    assert r2.status_code == 403


def test_profile():
    r = requests.get(BASE + "/api/auth/profile", headers=HEADERS)
    assert r.json()["code"] == 0
    assert r.json()["data"]["username"] == "admin"


def test_change_password():
    r = requests.put(BASE + "/api/auth/password", headers=HEADERS,
                     json={"old_password": "admin123", "new_password": "admin123"})
    assert r.json()["code"] == 0
