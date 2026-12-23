# -*- coding: utf-8 -*-
"""设备模拟运行数据管理接口"""
import csv
import io
from datetime import datetime, timedelta
from flask import Blueprint, Response, request
from ..models import db, Device, RunRecord, RUN_STATUS
from ..utils import ok, ApiError, get_json, require_fields, login_required, parse_int, parse_float

records_bp = Blueprint("records", __name__)


def _record_query(args):
    """按查询参数构造运行记录过滤条件（列表与导出共用）"""
    device_id = parse_int(args.get("device_id"))
    status = args.get("status", "").strip()
    start = args.get("start", "").strip()
    end = args.get("end", "").strip()
    q = RunRecord.query.join(Device, RunRecord.device_id == Device.id)
    if device_id:
        q = q.filter(RunRecord.device_id == device_id)
    if status:
        q = q.filter(RunRecord.status == status)
    if start:
        try:
            q = q.filter(RunRecord.collected_at >= datetime.strptime(start, "%Y-%m-%d"))
        except ValueError:
            raise ApiError("开始日期格式应为 YYYY-MM-DD")
    if end:
        try:
            q = q.filter(RunRecord.collected_at < datetime.strptime(end, "%Y-%m-%d") + timedelta(days=1))
        except ValueError:
            raise ApiError("结束日期格式应为 YYYY-MM-DD")
    return q


@records_bp.route("", methods=["GET"])
@login_required()
def record_list():
    """运行记录分页查询：按设备/状态/时间范围过滤"""
    page = max(parse_int(request.args.get("page"), 1) or 1, 1)
    size = min(max(parse_int(request.args.get("size"), 15) or 15, 1), 200)
    q = _record_query(request.args)
    total = q.count()
    rows = (q.order_by(RunRecord.collected_at.desc(), RunRecord.id.desc())
            .offset((page - 1) * size).limit(size).all())
    return ok({"total": total, "page": page, "size": size,
               "list": [r.to_dict() for r in rows]})


@records_bp.route("/export", methods=["GET"])
@login_required()
def record_export():
    """按当前筛选条件导出运行记录 CSV（UTF-8 BOM，Excel 直接打开不乱码）"""
    q = _record_query(request.args)
    rows = (q.order_by(RunRecord.collected_at.desc(), RunRecord.id.desc()).limit(5000).all())
    buf = io.StringIO()
    buf.write("\ufeff")
    writer = csv.writer(buf)
    writer.writerow(["ID", "设备编号", "设备名称", "转速(m/min)", "温度(℃)", "负载率(%)",
                     "电机电流(A)", "运行状态", "采集时间", "备注"])
    for r in rows:
        writer.writerow([r.id,
                         r.device.device_code if r.device else "",
                         r.device.device_name if r.device else "",
                         round(r.speed, 1), round(r.temperature, 1), round(r.load_rate, 1),
                         round(r.current_a, 1), RUN_STATUS.get(r.status, r.status),
                         r.collected_at.strftime("%Y-%m-%d %H:%M:%S"), r.remark or ""])
    resp = Response(buf.getvalue().encode("utf-8"), mimetype="text/csv; charset=utf-8")
    filename = "run_records_%s.csv" % datetime.now().strftime("%Y%m%d_%H%M%S")
    resp.headers["Content-Disposition"] = "attachment; filename=\"%s\"" % filename
    return resp


def _build_record(data):
    """根据请求数据构造 RunRecord（新增/修改共用）"""
    require_fields(data, ["device_id"])
    device = Device.query.get(parse_int(data["device_id"]))
    if not device:
        raise ApiError("关联设备不存在")
    record = RunRecord(
        device_id=device.id,
        device=device,
        speed=parse_float(data.get("speed"), 0.0) or 0.0,
        temperature=parse_float(data.get("temperature"), 0.0) or 0.0,
        load_rate=min(max(parse_float(data.get("load_rate"), 0.0) or 0.0, 0), 150),
        current_a=parse_float(data.get("current_a"), 0.0) or 0.0,
        remark=str(data.get("remark", "") or ""),
    )
    status = data.get("status", "normal")
    if status not in RUN_STATUS:
        raise ApiError("运行状态非法")
    record.status = status
    if data.get("collected_at"):
        try:
            record.collected_at = datetime.strptime(data["collected_at"], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            raise ApiError("采集时间格式应为 YYYY-MM-DD HH:MM:SS")
    return record


@records_bp.route("", methods=["POST"])
@login_required("admin", "operator")
def record_create():
    """手工录入运行数据，并联动刷新设备当前状态"""
    record = _build_record(get_json())
    db.session.add(record)
    record.device.status = record.status  # 后台数据维护联动设备状态
    db.session.commit()
    return ok(record.to_dict(), msg="运行记录已录入")


@records_bp.route("/<int:rid>", methods=["PUT"])
@login_required("admin", "operator")
def record_update(rid):
    record = RunRecord.query.get(rid)
    if not record:
        raise ApiError("运行记录不存在", http_status=404)
    data = get_json()
    if "device_id" in data:
        device = Device.query.get(parse_int(data["device_id"]))
        if not device:
            raise ApiError("关联设备不存在")
        record.device_id = device.id
    for f in ["speed", "temperature", "current_a"]:
        if f in data:
            setattr(record, f, parse_float(data[f], 0.0) or 0.0)
    if "load_rate" in data:
        record.load_rate = min(max(parse_float(data["load_rate"], 0.0) or 0.0, 0), 150)
    if "status" in data:
        if data["status"] not in RUN_STATUS:
            raise ApiError("运行状态非法")
        record.status = data["status"]
    if "remark" in data:
        record.remark = str(data.get("remark") or "")
    if data.get("collected_at"):
        try:
            record.collected_at = datetime.strptime(data["collected_at"], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            raise ApiError("采集时间格式应为 YYYY-MM-DD HH:MM:SS")
    db.session.commit()
    return ok(record.to_dict(), msg="运行记录已更新")


@records_bp.route("/<int:rid>", methods=["DELETE"])
@login_required("admin", "operator")
def record_delete(rid):
    record = RunRecord.query.get(rid)
    if not record:
        raise ApiError("运行记录不存在", http_status=404)
    db.session.delete(record)
    db.session.commit()
    return ok(msg="运行记录已删除")


@records_bp.route("/clear", methods=["DELETE"])
@login_required("admin")
def record_clear():
    """清空全部运行记录（谨慎操作）"""
    deleted = RunRecord.query.delete()
    db.session.commit()
    return ok({"deleted": deleted}, msg="已清空 %d 条运行记录" % deleted)
