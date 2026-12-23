# -*- coding: utf-8 -*-
"""登录认证与用户管理接口"""
from flask import Blueprint, g
from ..models import db, User, USER_ROLES
from ..utils import ok, ApiError, get_json, require_fields, login_required, generate_token, parse_int

auth_bp = Blueprint("auth", __name__)


@auth_bp.route("/login", methods=["POST"])
def login():
    """账号密码登录，返回 token 与用户信息"""
    data = get_json()
    require_fields(data, ["username", "password"])
    user = User.query.filter_by(username=data["username"].strip()).first()
    if not user or not user.check_password(data["password"]):
        raise ApiError("账号或密码错误", code=401, http_status=401)
    if not user.enabled:
        raise ApiError("账号已被禁用，请联系管理员")
    token = generate_token(user)
    return ok({"token": token, "user": user.to_dict()}, msg="登录成功")


@auth_bp.route("/profile", methods=["GET"])
@login_required()
def profile():
    """获取当前登录用户信息"""
    return ok(g.current_user.to_dict())


@auth_bp.route("/users", methods=["GET"])
@login_required("admin")
def user_list():
    """用户列表（仅管理员）"""
    users = User.query.order_by(User.id.asc()).all()
    return ok([u.to_dict() for u in users])


@auth_bp.route("/users", methods=["POST"])
@login_required("admin")
def user_create():
    """新增用户（仅管理员）"""
    data = get_json()
    require_fields(data, ["username", "password", "real_name", "role"])
    if data["role"] not in USER_ROLES:
        raise ApiError("角色非法")
    if User.query.filter_by(username=data["username"].strip()).first():
        raise ApiError("登录账号已存在")
    user = User(
        username=data["username"].strip(),
        real_name=data["real_name"],
        role=data["role"],
        phone=data.get("phone", ""),
        enabled=bool(data.get("enabled", True)),
    )
    user.set_password(data["password"])
    db.session.add(user)
    db.session.commit()
    return ok(user.to_dict(), msg="用户创建成功")


@auth_bp.route("/users/<int:uid>", methods=["PUT"])
@login_required("admin")
def user_update(uid):
    """修改用户信息/重置密码/启停用（仅管理员）"""
    user = User.query.get(uid)
    if not user:
        raise ApiError("用户不存在", http_status=404)
    data = get_json()
    if "real_name" in data:
        user.real_name = data["real_name"]
    if "role" in data:
        if data["role"] not in USER_ROLES:
            raise ApiError("角色非法")
        user.role = data["role"]
    if "phone" in data:
        user.phone = data.get("phone", "")
    if "enabled" in data:
        user.enabled = bool(data["enabled"])
    if data.get("password"):
        user.set_password(data["password"])
    db.session.commit()
    return ok(user.to_dict(), msg="用户信息已更新")


@auth_bp.route("/users/<int:uid>", methods=["DELETE"])
@login_required("admin")
def user_delete(uid):
    """删除用户（管理员不允许删除自己）"""
    user = User.query.get(uid)
    if not user:
        raise ApiError("用户不存在", http_status=404)
    if user.id == g.current_user.id:
        raise ApiError("不能删除当前登录账号")
    db.session.delete(user)
    db.session.commit()
    return ok(msg="用户已删除")


@auth_bp.route("/password", methods=["PUT"])
@login_required()
def change_password():
    """当前用户修改自己的密码"""
    data = get_json()
    require_fields(data, ["old_password", "new_password"])
    if not g.current_user.check_password(data["old_password"]):
        raise ApiError("原密码错误")
    if len(data["new_password"]) < 6:
        raise ApiError("新密码长度不能少于6位")
    g.current_user.set_password(data["new_password"])
    db.session.commit()
    return ok(msg="密码修改成功")
