# -*- coding: utf-8 -*-
"""
SSE 实时推送接口（Server-Sent Events）。
- 前端用 EventSource 连接 /api/stream/scene 或 /api/stream/sensors?token=xxx
  （EventSource 不能自定义 Header，故用查询参数传 token）；
- 数据库有提交（传感器采集 / 模拟器生成数据 / 后台修改）时立即推送最新数据；
- 15 秒无变化时发送注释心跳，保持连接不被代理断开。
"""
import json
import time

from flask import Blueprint, Response, stream_with_context

from ..events import current_version
from ..sensors import build_sensors_payload
from ..utils import login_required
from .dashboard import build_scene_payload

stream_bp = Blueprint("stream", __name__)


def _event_stream(build_payload, event_name):
    """通用 SSE 生成器：数据版本变化时推送一次，否则定时心跳。"""

    def generate():
        last_version = -1
        last_heartbeat = time.time()
        # 连接建立后立即推送一次当前完整数据
        while True:
            now = time.time()
            ver = current_version()
            if ver != last_version:
                last_version = ver
                payload = build_payload()
                yield "event: %s\ndata: %s\n\n" % (
                    event_name, json.dumps(payload, ensure_ascii=False))
                last_heartbeat = now
            elif now - last_heartbeat >= 15:
                last_heartbeat = now
                yield ": heartbeat\n\n"
            time.sleep(0.5)

    return generate()


def _sse_response(generator):
    headers = {
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
        "Connection": "keep-alive",
    }
    return Response(stream_with_context(generator), mimetype="text/event-stream",
                    headers=headers)


@stream_bp.route("/scene", methods=["GET"])
@login_required()
def scene_stream():
    """三维场景数据实时推送"""
    return _sse_response(_event_stream(build_scene_payload, "scene"))


@stream_bp.route("/sensors", methods=["GET"])
@login_required()
def sensors_stream():
    """传感系统实时数据推送（传感器 → 数据端）"""
    return _sse_response(_event_stream(build_sensors_payload, "sensors"))
