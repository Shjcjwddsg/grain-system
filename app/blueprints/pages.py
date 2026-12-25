# -*- coding: utf-8 -*-
"""页面路由：渲染管理端与三维可视化页面（页面本身不鉴权，数据由 API 鉴权）"""
from flask import Blueprint, render_template, redirect, url_for

pages_bp = Blueprint("pages", __name__)


@pages_bp.route("/")
def index():
    return redirect(url_for("pages.login_page"))


@pages_bp.route("/login")
def login_page():
    return render_template("login.html")


@pages_bp.route("/dashboard")
def dashboard_page():
    return render_template("dashboard.html", active="dashboard")


@pages_bp.route("/devices")
def devices_page():
    return render_template("devices.html", active="devices")


@pages_bp.route("/records")
def records_page():
    return render_template("records.html", active="records")


@pages_bp.route("/alerts")
def alerts_page():
    return render_template("alerts.html", active="alerts")


@pages_bp.route("/users")
def users_page():
    return render_template("users.html", active="users")


@pages_bp.route("/viewer")
def viewer_page():
    return render_template("viewer.html", active="viewer")


@pages_bp.route("/sensors")
def sensors_page():
    """传感系统：传感器实时采集与数据端更新"""
    return render_template("sensors.html", active="sensors")


@pages_bp.route("/screen")
def screen_page():
    """全屏数据大屏"""
    return render_template("screen.html")


@pages_bp.route("/trends")
def trends_page():
    """设备历史趋势与导出"""
    return render_template("trends.html", active="trends")
