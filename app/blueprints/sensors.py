# -*- coding: utf-8 -*-
"""传感系统接口：传感器实时读数、手动触发采集（传感器 → 数据端）"""
from flask import Blueprint, current_app

from ..utils import ok, login_required
from ..sensors import build_sensors_payload
from ..simulator import collect_once

sensors_bp = Blueprint("sensors", __name__)


@sensors_bp.route("", methods=["GET"])
@login_required()
def sensor_list():
    """全部传感器实时读数（值来自数据端最新运行记录）"""
    return ok(build_sensors_payload())


@sensors_bp.route("/sample", methods=["POST"])
@login_required("admin", "operator")
def sensor_sample():
    """立即触发一次传感器采集：采样 → 写入数据端 → 返回最新读数"""
    collect_once(current_app._get_current_object())
    payload = build_sensors_payload()
    payload["collected_devices"] = len({s["device_id"] for s in payload["sensors"]})
    return ok(payload)
