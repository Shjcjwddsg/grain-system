# -*- coding: utf-8 -*-
"""
应用工厂：初始化数据库、注册蓝图、启动模拟数据生成线程
"""
from flask import Flask, jsonify
from config import Config
from .models import db
from .utils import ApiError
from .blueprints.auth import auth_bp
from .blueprints.devices import devices_bp
from .blueprints.records import records_bp
from .blueprints.alerts import alerts_bp
from .blueprints.dashboard import dashboard_bp
from .blueprints.sensors import sensors_bp
from .blueprints.stream import stream_bp
from .blueprints.pages import pages_bp
from . import events


def create_app(config_class=Config, run_simulator=None):
    app = Flask(__name__)
    app.config.from_object(config_class)
    # 开发/演示时禁用静态资源与模板缓存，改完页面刷新即生效
    # 注意：Flask 默认配置里这两个键已存在（值为 None），不能用 setdefault
    app.config["SEND_FILE_MAX_AGE_DEFAULT"] = 0
    app.config["TEMPLATES_AUTO_RELOAD"] = True

    db.init_app(app)
    events.register_listeners()
    with app.app_context():
        db.create_all()

    # 注册 API 蓝图
    app.register_blueprint(auth_bp, url_prefix="/api/auth")
    app.register_blueprint(devices_bp, url_prefix="/api/devices")
    app.register_blueprint(records_bp, url_prefix="/api/records")
    app.register_blueprint(alerts_bp, url_prefix="/api/alerts")
    app.register_blueprint(dashboard_bp, url_prefix="/api/dashboard")
    app.register_blueprint(sensors_bp, url_prefix="/api/sensors")
    app.register_blueprint(stream_bp, url_prefix="/api/stream")
    # 页面与三维场景接口
    app.register_blueprint(pages_bp)

    # 统一异常处理：所有接口异常均返回 JSON
    @app.errorhandler(ApiError)
    def handle_api_error(e):
        return jsonify(code=e.code, msg=e.msg, data=None), e.http_status

    @app.errorhandler(404)
    def handle_404(e):
        from flask import request
        if request.path.startswith("/api/"):
            return jsonify(code=404, msg="接口不存在", data=None), 404
        return jsonify(code=404, msg="资源不存在", data=None), 404

    @app.errorhandler(500)
    def handle_500(e):
        return jsonify(code=500, msg="服务器内部错误: %s" % e, data=None), 500

    # 启动模拟运行数据生成器（debug+reloader 时仅在子进程启动一次）
    import os
    enabled = app.config.get("SIMULATOR_ENABLED") if run_simulator is None else run_simulator
    if enabled:
        reloader_parent = app.debug and os.environ.get("WERKZEUG_RUN_MAIN") != "true"
        if not reloader_parent:
            from .simulator import start_simulator
            start_simulator(app)

    return app
