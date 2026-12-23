# -*- coding: utf-8 -*-
"""异常告警记录管理接口"""
import csv
import io
from datetime import datetime, timedelta
from flask import Blueprint, Response, request, g
from ..models import db, Device, AlertRecord, ALERT_TYPES, ALERT_LEVELS
from ..utils import ok, ApiError, get_json, require_fields, login_required, parse_int

alerts_bp = Blueprint("alerts", __name__)


def _alert_query(args):
    """按查询参数构造告警过滤条件（列表与导出共用）"""
    device_id = parse_int(args.get("device_id"))
    level = args.get("alert_level", "").strip()
    handled = args.get("handled", "").strip()
    keyword = args.get("keyword", "").strip()
    start = args.get("start", "").strip()
    end = args.get("end", "").strip()
    q = AlertRecord.query
    if device_id:
        q = q.filter(AlertRecord.device_id == device_id)
    if level in ALERT_LEVELS:
        q = q.filter(AlertRecord.alert_level == level)
    if handled == "1":
        q = q.filter(AlertRecord.handled.is_(True))
    elif handled == "0":
        q = q.filter(AlertRecord.handled.is_(False))
    if keyword:
        q = q.filter(db.or_(AlertRecord.content.contains(keyword),
                            AlertRecord.alert_type.contains(keyword)))
    if start:
        try:
            q = q.filter(AlertRecord.occurred_at >= datetime.strptime(start, "%Y-%m-%d"))
        except ValueError:
            raise ApiError("开始日期格式应为 YYYY-MM-DD")
    if end:
        try:
            q = q.filter(AlertRecord.occurred_at < datetime.strptime(end, "%Y-%m-%d") + timedelta(days=1))
        except ValueError:
            raise ApiError("结束日期格式应为 YYYY-MM-DD")
    return q


@alerts_bp.route("", methods=["GET"])
@login_required()
def alert_list():
    """告警记录分页查询：按设备/级别/类型/处理状态/时间过滤"""
    page = max(parse_int(request.args.get("page"), 1) or 1, 1)
    size = min(max(parse_int(request.args.get("size"), 15) or 15, 1), 200)
    q = _alert_query(request.args)
    total = q.count()
    rows = (q.order_by(AlertRecord.occurred_at.desc(), AlertRecord.id.desc())
            .offset((page - 1) * size).limit(size).all())
    return ok({"total": total, "page": page, "size": size,
               "list": [a.to_dict() for a in rows]})


@alerts_bp.route("/export", methods=["GET"])
@login_required()
def alert_export():
    """按当前筛选条件导出告警记录 CSV（UTF-8 BOM）"""
    q = _alert_query(request.args)
    rows = (q.order_by(AlertRecord.occurred_at.desc(), AlertRecord.id.desc()).limit(5000).all())
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow(["ID", "设备编号", "设备名称", "告警类型", "告警级别", "告警内容",
                     "发生时间", "是否处理", "处理人", "处理说明", "处理时间"])
    for a in rows:
        writer.writerow([a.id,
                         a.device.device_code if a.device else "",
                         a.device.device_name if a.device else "",
                         a.alert_type,
                         ALERT_LEVELS.get(a.alert_level, a.alert_level),
                         a.content,
                         a.occurred_at.strftime("%Y-%m-%d %H:%M:%S"),
                         "已处理" if a.handled else "未处理",
                         a.handled_by or "", a.handle_remark or "",
                         a.handled_at.strftime("%Y-%m-%d %H:%M:%S") if a.handled_at else ""])
    resp = Response(buf.getvalue().encode("utf-8"), mimetype="text/csv; charset=utf-8")
    filename = "alerts_%s.csv" % datetime.now().strftime("%Y%m%d_%H%M%S")
    resp.headers["Content-Disposition"] = "attachment; filename=\"%s\"" % filename
    return resp


@alerts_bp.route("", methods=["POST"])
@login_required("admin", "operator")
def alert_create():
    """人工登记告警"""
    data = get_json()
    require_fields(data, ["device_id", "alert_type", "content"])
    device = Device.query.get(parse_int(data["device_id"]))
    if not device:
        raise ApiError("关联设备不存在")
    if data["alert_type"] not in ALERT_TYPES:
        raise ApiError("告警类型非法")
    level = data.get("alert_level", "warning")
    if level not in ALERT_LEVELS:
        raise ApiError("告警级别非法")
    alert = AlertRecord(device_id=device.id, alert_type=data["alert_type"],
                        alert_level=level, content=data["content"])
    if data.get("occurred_at"):
        try:
            alert.occurred_at = datetime.strptime(data["occurred_at"], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            raise ApiError("告警时间格式应为 YYYY-MM-DD HH:MM:SS")
    db.session.add(alert)
    # 告警联动设备状态
    device.status = "fault" if level == "fault" else "warning"
    db.session.commit()
    return ok(alert.to_dict(), msg="告警已登记")


@alerts_bp.route("/<int:aid>", methods=["DELETE"])
@login_required("admin", "operator")
def alert_delete(aid):
    alert = AlertRecord.query.get(aid)
    if not alert:
        raise ApiError("告警记录不存在", http_status=404)
    db.session.delete(alert)
    db.session.commit()
    return ok(msg="告警记录已删除")


@alerts_bp.route("/<int:aid>/handle", methods=["POST"])
@login_required("admin", "operator")
def alert_handle(aid):
    """处理告警：填写处理说明，设备恢复正常（如无其他未处理告警）"""
    alert = AlertRecord.query.get(aid)
    if not alert:
        raise ApiError("告警记录不存在", http_status=404)
    if alert.handled:
        raise ApiError("该告警已处理，请勿重复提交")
    data = get_json()
    remark = str(data.get("handle_remark", "")).strip()
    if not remark:
        raise ApiError("请填写处理说明")
    alert.handled = True
    alert.handle_remark = remark
    alert.handled_by = g.current_user.real_name
    alert.handled_at = datetime.now()
    # 若该设备已无未处理告警，则恢复为正常（联动三维场景变绿）
    remain = AlertRecord.query.filter_by(device_id=alert.device_id, handled=False).count()
    if remain == 0:
        alert.device.status = "normal"
    db.session.commit()
    return ok(alert.to_dict(), msg="告警已处理，设备状态已联动更新")
