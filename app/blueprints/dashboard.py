# -*- coding: utf-8 -*-
"""仪表盘统计与三维场景数据接口"""
from collections import OrderedDict
from datetime import datetime, timedelta

from flask import Blueprint, request
from sqlalchemy import Integer, cast, func

from ..models import db, Device, RunRecord, AlertRecord, RUN_STATUS, DEVICE_TYPES, STATUS_COLOR
from ..utils import ok, login_required, parse_int, parse_float

dashboard_bp = Blueprint("dashboard", __name__)


def build_scene_payload():
    """组装三维场景数据（/api/dashboard/scene 与 SSE 推送共用）"""
    devices = Device.query.order_by(Device.id.asc()).all()
    result = []
    for d in devices:
        latest = d.records.order_by(RunRecord.collected_at.desc()).first()
        unhandled = d.alerts.filter_by(handled=False).count()
        item = d.to_dict()
        item["latest_record"] = latest.to_dict() if latest else None
        item["unhandled_alerts"] = unhandled
        result.append(item)
    return {
        "server_time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "devices": result,
    }


@dashboard_bp.route("/summary", methods=["GET"])
@login_required()
def summary():
    """首页看板：设备状态分布、告警统计、近期数据"""
    devices = Device.query.all()
    status_count = {k: 0 for k in RUN_STATUS}
    type_count = {k: 0 for k in DEVICE_TYPES}
    for d in devices:
        status_count[d.status] = status_count.get(d.status, 0) + 1
        type_count[d.device_type] = type_count.get(d.device_type, 0) + 1

    now = datetime.now()
    today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)
    unhandled = AlertRecord.query.filter_by(handled=False).count()
    today_alerts = AlertRecord.query.filter(AlertRecord.occurred_at >= today_start).count()
    today_records = RunRecord.query.filter(RunRecord.collected_at >= today_start).count()

    latest_alerts = (AlertRecord.query.order_by(AlertRecord.occurred_at.desc())
                     .limit(8).all())
    return ok(OrderedDict([
        ("device_total", len(devices)),
        ("status_count", status_count),
        ("status_color", STATUS_COLOR),
        ("type_count", type_count),
        ("type_name", DEVICE_TYPES),
        ("unhandled_alerts", unhandled),
        ("today_alerts", today_alerts),
        ("today_records", today_records),
        ("latest_alerts", [a.to_dict() for a in latest_alerts]),
        ("server_time", now.strftime("%Y-%m-%d %H:%M:%S")),
    ]))


@dashboard_bp.route("/trend", methods=["GET"])
@login_required()
def trend():
    """平均温度与平均转速趋势。
    - 不传 hours：沿用旧口径，取最近 120 条记录按 10 条一组聚合（共 12 点）；
    - 传 hours（如 24）：按时间范围均匀分桶聚合，供大屏与历史趋势使用。
    """
    hours = parse_float(request.args.get("hours"), 0)
    if hours and hours > 0:
        buckets = parse_int(request.args.get("buckets"), 24) or 24
        buckets = min(max(buckets, 4), 48)
        end = datetime.now()
        start = end - timedelta(hours=hours)
        span = (end - start).total_seconds()
        step = span / buckets
        # 在数据库端按时间桶聚合求平均，避免把成千上万条明细读进 Python
        if db.engine.dialect.name == "mysql":
            epoch = func.unix_timestamp(RunRecord.collected_at)
            base = func.unix_timestamp(start.strftime("%Y-%m-%d %H:%M:%S"))
        else:
            epoch = func.julianday(RunRecord.collected_at) * 86400.0
            base = func.julianday(start.strftime("%Y-%m-%d %H:%M:%S")) * 86400.0
        bucket_idx = cast((epoch - base) / step, Integer)
        agg = (db.session.query(bucket_idx.label("b"),
                                func.avg(RunRecord.speed).label("speed"),
                                func.avg(RunRecord.temperature).label("temperature"))
               .filter(RunRecord.collected_at >= start)
               .group_by(bucket_idx).all())
        by_idx = {}
        for b, sp, tp in agg:
            if b is None:
                continue
            idx = min(max(int(b), 0), buckets - 1)
            by_idx[idx] = (sp, tp)
        labels, speed, temperature = [], [], []
        fmt = "%H:%M" if hours <= 6 else "%m-%d %H:00"
        start_ts = start.timestamp()
        for i in range(buckets):
            ts = datetime.fromtimestamp(start_ts + step * (i + 0.5))
            labels.append(ts.strftime(fmt))
            if i in by_idx and by_idx[i][0] is not None:
                speed.append(round(by_idx[i][0], 1))
                temperature.append(round(by_idx[i][1], 1))
            else:
                speed.append(None)
                temperature.append(None)
        return ok({"labels": labels, "speed": speed, "temperature": temperature,
                   "hours": hours, "buckets": buckets})

    rows = (RunRecord.query.order_by(RunRecord.collected_at.desc()).limit(120).all())
    rows = list(reversed(rows))
    if not rows:
        return ok({"labels": [], "speed": [], "temperature": []})
    bucket = 10
    labels, speed, temperature = [], [], []
    for i in range(0, len(rows), bucket):
        part = rows[i:i + bucket]
        labels.append(part[-1].collected_at.strftime("%H:%M"))
        speed.append(round(sum(r.speed for r in part) / len(part), 1))
        temperature.append(round(sum(r.temperature for r in part) / len(part), 1))
    return ok({"labels": labels, "speed": speed, "temperature": temperature})


@dashboard_bp.route("/ranking", methods=["GET"])
@login_required()
def ranking():
    """设备实时指标排行（默认按最新温度降序），供大屏/看板展示"""
    metric = request.args.get("metric", "temperature")
    if metric not in ("temperature", "load_rate", "speed"):
        metric = "temperature"
    limit = min(max(parse_int(request.args.get("limit"), 5) or 5, 1), 20)
    devices = Device.query.order_by(Device.id.asc()).all()
    items = []
    for d in devices:
        latest = d.records.order_by(RunRecord.collected_at.desc()).first()
        if not latest:
            continue
        items.append({
            "id": d.id,
            "device_code": d.device_code,
            "device_name": d.device_name,
            "device_type_name": DEVICE_TYPES.get(d.device_type, d.device_type),
            "status": d.status,
            "status_name": RUN_STATUS.get(d.status, d.status),
            "status_color": STATUS_COLOR.get(d.status, "#94a3b8"),
            "speed": round(latest.speed, 1),
            "temperature": round(latest.temperature, 1),
            "load_rate": round(latest.load_rate, 1),
            "current_a": round(latest.current_a, 1),
            "collected_at": latest.collected_at.strftime("%Y-%m-%d %H:%M:%S"),
        })
    items.sort(key=lambda x: x[metric], reverse=True)
    return ok({"metric": metric, "list": items[:limit], "total": len(items)})


@dashboard_bp.route("/scene", methods=["GET"])
@login_required()
def scene_data():
    """三维可视化场景数据：全部设备布局 + 最新运行参数（供 Three.js 轮询/推送联动）"""
    return ok(build_scene_payload())
