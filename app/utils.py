# -*- coding: utf-8 -*-
"""通用工具：统一 JSON 响应、Token 鉴权装饰器、参数校验"""
import time
import functools
from flask import jsonify, request, g
from itsdangerous import URLSafeTimedSerializer, BadSignature, BadData


class ApiError(Exception):
    """业务异常，由全局错误处理器统一转 JSON"""

    def __init__(self, msg, code=1, http_status=400):
        super().__init__(msg)
        self.msg = msg
        self.code = code
        self.http_status = http_status


def ok(data=None, msg="success"):
    return jsonify({"code": 0, "msg": msg, "data": data})


def fail(msg="请求失败", code=1, http_status=400):
    return jsonify({"code": code, "msg": msg, "data": None}), http_status


def _serializer():
    from flask import current_app
    return URLSafeTimedSerializer(current_app.config["SECRET_KEY"], salt="grain-login")


def generate_token(user):
    """为登录用户生成 token"""
    return _serializer().dumps({"uid": user.id, "username": user.username, "role": user.role})


def parse_token(token):
    from flask import current_app
    try:
        return _serializer().loads(token, max_age=current_app.config["TOKEN_EXPIRES"])
    except (BadSignature, BadData):
        return None


def login_required(*roles):
    """登录鉴权装饰器；可传入允许的角色列表，如 @login_required('admin')"""
    def decorator(fn):
        @functools.wraps(fn)
        def wrapper(*args, **kwargs):
            auth = request.headers.get("Authorization", "")
            token = auth[7:] if auth.startswith("Bearer ") else request.args.get("token", "")
            payload = parse_token(token) if token else None
            if not payload:
                raise ApiError("未登录或登录已过期，请重新登录", code=401, http_status=401)
            from .models import User
            user = User.query.get(payload.get("uid"))
            if not user or not user.enabled:
                raise ApiError("账号不存在或已被禁用", code=403, http_status=403)
            if roles and user.role not in roles:
                raise ApiError("权限不足，需要角色：%s" % "/".join(roles), code=403, http_status=403)
            g.current_user = user
            return fn(*args, **kwargs)
        return wrapper
    return decorator


def get_json():
    """获取 JSON 请求体（兼容空 body）"""
    return request.get_json(silent=True) or {}


def require_fields(data, fields):
    """校验必填字段"""
    missing = [f for f in fields if data.get(f) in (None, "")]
    if missing:
        raise ApiError("缺少必填字段：%s" % "、".join(missing))


def parse_int(value, default=None):
    try:
        return int(value)
    except (TypeError, ValueError):
        return default


def parse_float(value, default=None):
    try:
        return float(value)
    except (TypeError, ValueError):
        return default
