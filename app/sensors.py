# -*- coding: utf-8 -*-
"""
模拟传感系统（演示用，不对接现场硬件）。

传感网络结构：
- 每台设备部署 4 个传感器：温度 / 转速 / 负载 / 电流；
- 采集网关按 SIMULATOR_INTERVAL（默认 6 秒）周期采样，把同一时刻的 4 个读数
  聚合成一条运行记录写入数据端（run_record 表）；
- 数据端入库后通过事件版本号 + SSE（/api/stream/sensors、/api/stream/scene）
  推送到传感系统页面、数据大屏、运行总览与三维场景；
- 支持手动触发一次采集（POST /api/sensors/sample），用于演示
  “传感器 → 采集网关 → 数据端 → 展示端”的实时数据链路。
"""
from datetime import datetime

from flask import current_app

from .models import db, Device, RunRecord, RUN_STATUS, STATUS_COLOR

# 每台设备部署的传感器类型（与 run_record 字段一一对应）
SENSOR_TYPES = [
    {"key": "temperature", "name": "温度", "unit": "℃", "field": "temperature",
     "icon": "thermometer", "prefix": "TMP"},
    {"key": "speed", "name": "转速", "unit": "m/min", "field": "speed",
     "icon": "gauge", "prefix": "SPD"},
    {"key": "load", "name": "负载", "unit": "%", "field": "load_rate",
     "icon": "percent", "prefix": "LOAD"},
    {"key": "current", "name": "电流", "unit": "A", "field": "current_a",
     "icon": "zap", "prefix": "CUR"},
]

# 传感器状态 → 中文说明（与设备状态区分：这是单个测点的状态）
SENSOR_STATES = {"normal": "正常", "warning": "预警", "fault": "故障", "offline": "离线"}


def sensor_state(device, key, value, record):
    """按单个测点的阈值判断传感器状态，返回 (state, state_name)。"""
    if value is None:
        return "offline", SENSOR_STATES["offline"]
    rated = device.rated_speed or 1.0
    if key == "temperature":
        if value >= 70:
            return "fault", "超限"
        if value >= 55:
            return "warning", "偏高"
    elif key == "speed":
        if record is not None and record.status == "stopped":
            return "normal", "正常"
        if value <= 0.5:
            return "fault", "停转"
        deviation = abs(value - rated) / rated
        if record is not None and record.status == "fault" and deviation > 0.2:
            return "fault", "异常"
        if deviation > 0.10:
            return "warning", "偏差"
    elif key == "load":
        if value > 120:
            return "fault", "过载"
        if value > 100:
            return "warning", "偏高"
    elif key == "current":
        if record is not None and record.status == "fault" and value <= 0.05:
            return "fault", "无电流"
        if value > rated / 30.0 * 1.35:
            return "warning", "偏高"
    return "normal", "正常"


def build_sensors_payload():
    """组装传感系统实时数据（供 /api/sensors 与 SSE 推送共用）。"""
    devices = Device.query.order_by(Device.id.asc()).all()
    interval = current_app.config.get("SIMULATOR_INTERVAL", 6)
    today_start = datetime.now().replace(hour=0, minute=0, second=0, microsecond=0)

    sensors = []
    online = 0
    abnormal = 0
    for d in devices:
        latest = d.records.order_by(RunRecord.collected_at.desc()).first()
        for t in SENSOR_TYPES:
            value = getattr(latest, t["field"]) if latest else None
            state, state_name = sensor_state(d, t["key"], value, latest)
            if value is not None:
                online += 1
            if state in ("warning", "fault"):
                abnormal += 1
            sensors.append({
                "id": "%s-%s" % (d.id, t["key"]),
                "code": "%s-%s" % (t["prefix"], d.device_code),
                "name": "%s传感器" % t["name"],
                "type": t["key"],
                "type_name": t["name"],
                "unit": t["unit"],
                "icon": t["icon"],
                "device_id": d.id,
                "device_code": d.device_code,
                "device_name": d.device_name,
                "device_type": d.device_type,
                "device_status": d.status,
                "device_status_name": RUN_STATUS.get(d.status, d.status),
                "device_status_color": STATUS_COLOR.get(d.status, "#94a3b8"),
                "value": round(value, 1) if value is not None else None,
                "state": state,
                "state_name": state_name,
                "online": value is not None,
                "collected_at": (latest.collected_at.strftime("%Y-%m-%d %H:%M:%S")
                                 if latest else ""),
            })

    today_records = RunRecord.query.filter(RunRecord.collected_at >= today_start).count()
    last_record = RunRecord.query.order_by(RunRecord.collected_at.desc()).first()
    record_total = RunRecord.query.count()
    latest_records = (RunRecord.query.order_by(RunRecord.collected_at.desc())
                      .limit(8).all())

    return {
        "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "interval": interval,
        "sensor_types": [dict(t) for t in SENSOR_TYPES],
        "summary": {
            "sensor_total": len(sensors),
            "online": online,
            "abnormal": abnormal,
            "device_total": len(devices),
            "today_samples": today_records * len(SENSOR_TYPES),
            "today_records": today_records,
            "record_total": record_total,
            "last_record_time": (last_record.collected_at.strftime("%Y-%m-%d %H:%M:%S")
                                 if last_record else ""),
        },
        "sensors": sensors,
        "latest_records": [r.to_dict() for r in latest_records],
    }
