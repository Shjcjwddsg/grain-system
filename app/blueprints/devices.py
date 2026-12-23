# -*- coding: utf-8 -*-
"""设备台账管理接口（增删改查 + 三维场景设备数据）"""
from datetime import datetime, timedelta
from flask import Blueprint, request, g
from ..models import (db, Device, RunRecord, DEVICE_TYPES, RUN_STATUS,
                      DEVICE_MODEL_FILE, DEVICE_RATED_SPEED)
from ..utils import ok, ApiError, get_json, require_fields, login_required, parse_int, parse_float

devices_bp = Blueprint("devices", __name__)


@devices_bp.route("", methods=["GET"])
@login_required()
def device_list():
    """设备台账分页查询，支持关键字/类型/状态/粮仓过滤"""
    keyword = request.args.get("keyword", "").strip()
    device_type = request.args.get("device_type", "").strip()
    status = request.args.get("status", "").strip()
    warehouse = request.args.get("warehouse", "").strip()
    page = max(parse_int(request.args.get("page"), 1) or 1, 1)
    size = min(max(parse_int(request.args.get("size"), 10) or 10, 1), 200)

    q = Device.query
    if keyword:
        q = q.filter(db.or_(Device.device_code.contains(keyword),
                            Device.device_name.contains(keyword),
                            Device.model_spec.contains(keyword)))
    if device_type:
        q = q.filter_by(device_type=device_type)
    if status:
        q = q.filter_by(status=status)
    if warehouse:
        q = q.filter(Device.warehouse.contains(warehouse))
    total = q.count()
    rows = q.order_by(Device.id.asc()).offset((page - 1) * size).limit(size).all()
    return ok({"total": total, "page": page, "size": size,
               "list": [d.to_dict(with_latest=True) for d in rows]})


@devices_bp.route("/all", methods=["GET"])
@login_required()
def device_all():
    """不分页的精简设备列表（供下拉框使用）"""
    rows = Device.query.order_by(Device.id.asc()).all()
    return ok([{"id": d.id, "device_code": d.device_code, "device_name": d.device_name,
                "device_type": d.device_type, "warehouse": d.warehouse,
                "status": d.status} for d in rows])


@devices_bp.route("/meta", methods=["GET"])
@login_required()
def device_meta():
    """设备类型、状态、模型文件、粮仓位置等字典数据"""
    warehouses = [r[0] for r in db.session.query(Device.warehouse).distinct().all()]
    return ok({"device_types": DEVICE_TYPES, "run_status": RUN_STATUS,
               "model_files": DEVICE_MODEL_FILE, "warehouses": warehouses})


@devices_bp.route("/<int:did>", methods=["GET"])
@login_required()
def device_detail(did):
    d = Device.query.get(did)
    if not d:
        raise ApiError("设备不存在", http_status=404)
    data = d.to_dict(with_latest=True)
    return ok(data)


def _populate_device(d, data, partial=False):
    """用请求数据填充设备字段（新增/修改共用）"""
    fields_str = ["device_code", "device_name", "device_type", "model_spec",
                  "manufacturer", "warehouse", "remark"]
    fields_float = ["rated_speed", "pos_x", "pos_z", "rotation_y"]
    for f in fields_str:
        if f in data:
            setattr(d, f, str(data[f]).strip() if data[f] is not None else "")
    for f in fields_float:
        if f in data:
            setattr(d, f, parse_float(data[f], 0.0))
    if "device_type" in data and data.get("device_type") not in DEVICE_TYPES:
        raise ApiError("设备类型非法")
    if "status" in data:
        if data["status"] not in RUN_STATUS:
            raise ApiError("运行状态非法")
        d.status = data["status"]
    if data.get("install_date"):
        try:
            d.install_date = datetime.strptime(data["install_date"], "%Y-%m-%d").date()
        except ValueError:
            raise ApiError("安装日期格式应为 YYYY-MM-DD")
    elif "install_date" in data:
        d.install_date = None
    # 未显式指定额定速度时，按设备类型给默认值
    if not d.rated_speed and d.device_type:
        d.rated_speed = DEVICE_RATED_SPEED.get(d.device_type, 0)


@devices_bp.route("", methods=["POST"])
@login_required("admin", "operator")
def device_create():
    data = get_json()
    require_fields(data, ["device_code", "device_name", "device_type", "warehouse"])
    if Device.query.filter_by(device_code=data["device_code"].strip()).first():
        raise ApiError("设备编号已存在")
    d = Device(status="normal")
    _populate_device(d, data)
    db.session.add(d)
    db.session.commit()
    return ok(d.to_dict(), msg="设备台账创建成功")


@devices_bp.route("/<int:did>", methods=["PUT"])
@login_required("admin", "operator")
def device_update(did):
    d = Device.query.get(did)
    if not d:
        raise ApiError("设备不存在", http_status=404)
    data = get_json()
    if data.get("device_code") and Device.query.filter(
            Device.device_code == data["device_code"], Device.id != did).first():
        raise ApiError("设备编号与其他设备重复")
    _populate_device(d, data, partial=True)
    db.session.commit()
    return ok(d.to_dict(), msg="设备信息已更新")


@devices_bp.route("/<int:did>", methods=["DELETE"])
@login_required("admin")
def device_delete(did):
    d = Device.query.get(did)
    if not d:
        raise ApiError("设备不存在", http_status=404)
    db.session.delete(d)  # 级联删除运行记录与告警
    db.session.commit()
    return ok(msg="设备及其历史数据已删除")


@devices_bp.route("/<int:did>/records", methods=["GET"])
@login_required()
def device_records(did):
    """单台设备的最近运行曲线数据（三维弹窗/详情图表用）"""
    d = Device.query.get(did)
    if not d:
        raise ApiError("设备不存在", http_status=404)
    limit = min(parse_int(request.args.get("limit"), 30) or 30, 300)
    rows = (RunRecord.query.filter_by(device_id=did)
            .order_by(RunRecord.collected_at.desc()).limit(limit).all())
    rows.reverse()
    return ok([r.to_dict() for r in rows])


@devices_bp.route("/<int:did>/history", methods=["GET"])
@login_required()
def device_history(did):
    """单台设备历史趋势：按小时范围取运行数据并分桶聚合，同时给出均值/极值统计。
    参数：hours（默认 6，最大 168）、points（默认 120，最大 400）
    """
    d = Device.query.get(did)
    if not d:
        raise ApiError("设备不存在", http_status=404)
    hours = parse_float(request.args.get("hours"), 6) or 6
    hours = min(max(hours, 0.1), 168)
    points = parse_int(request.args.get("points"), 120) or 120
    points = min(max(points, 10), 400)
    start = datetime.now() - timedelta(hours=hours)
    rows = (RunRecord.query.filter(RunRecord.device_id == did,
                                   RunRecord.collected_at >= start)
            .order_by(RunRecord.collected_at.asc()).all())

    # 数据点多于目标点数时，按桶平均降采样，保证前端绘图流畅
    series = []
    if len(rows) > points:
        groups = [[] for _ in range(points)]
        span = (rows[-1].collected_at - rows[0].collected_at).total_seconds() or 1
        for r in rows:
            idx = int((r.collected_at - rows[0].collected_at).total_seconds() / span * (points - 1))
            groups[min(max(idx, 0), points - 1)].append(r)
        for g in groups:
            if not g:
                continue
            t = g[-1].collected_at
            series.append({
                "t": t.strftime("%H:%M" if hours <= 6 else "%m-%d %H:%M"),
                "ts": int(t.timestamp() * 1000),
                "speed": round(sum(x.speed for x in g) / len(g), 1),
                "temperature": round(sum(x.temperature for x in g) / len(g), 1),
                "load_rate": round(sum(x.load_rate for x in g) / len(g), 1),
            })
    else:
        fmt = "%H:%M" if hours <= 6 else "%m-%d %H:%M"
        for r in rows:
            series.append({
                "t": r.collected_at.strftime(fmt),
                "ts": int(r.collected_at.timestamp() * 1000),
                "speed": round(r.speed, 1),
                "temperature": round(r.temperature, 1),
                "load_rate": round(r.load_rate, 1),
            })

    # 统计基于原始记录计算（不受降采样影响），保证均值/极值真实
    def stat(key):
        vals = [getattr(r, key) for r in rows]
        if not vals:
            return {"avg": 0, "max": 0, "min": 0}
        return {"avg": round(sum(vals) / len(vals), 1),
                "max": round(max(vals), 1), "min": round(min(vals), 1)}

    return ok({
        "device": d.to_dict(),
        "hours": hours,
        "points": len(series),
        "rows": len(rows),
        "series": series,
        "stats": {"speed": stat("speed"), "temperature": stat("temperature"),
                  "load_rate": stat("load_rate")},
    })
