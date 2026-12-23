# -*- coding: utf-8 -*-
"""
SSE 实时推送接口（Server-Sent Events）。
- 前端用 EventSource 连接 /api/stream/scene?token=xxx（EventSource 不能自定义 Header，故用查询参数传 token）；
- 数据库有提交（模拟器生成数据 / 后台修改设备状态）时立即推送最新三维场景数据；
- 15 秒无变化时发送注释心跳，保持连接不被代理断开。
"""
import json
import time

from flask import Blueprint, Response, stream_with_context

from ..events import current_version
from ..utils import login_required
from .dashboard import build_scene_payload

stream_bp = Blueprint("stream", __name__)


@stream_bp.route("/scene", methods=["GET"])
@login_required()
def scene_stream():
    """三维场景数据实时推送"""

    def generate():
        last_version = -1
        last_heartbeat = time.time()
        # 连接建立后立即推送一次当前完整数据
        while True:
            now = time.time()
            ver = current_version()
            if ver != last_version:
                last_version = ver
                payload = build_scene_payload()
                yield "event: scene\ndata: %s\n\n" % json.dumps(payload, ensure_ascii=False)
                last_heartbeat = now
            elif now - last_heartbeat >= 15:
                last_heartbeat = now
                yield ": heartbeat\n\n"
            time.sleep(0.5)

    headers = {
        "Cache-Control": "no-cache",
        "X-Accel-Buffering": "no",
        "Connection": "keep-alive",
    }
    return Response(stream_with_context(generate()), mimetype="text/event-stream", headers=headers)
