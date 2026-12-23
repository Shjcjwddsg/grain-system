# -*- coding: utf-8 -*-
"""
系统配置
默认使用 SQLite，零配置即可运行；如需按任务书要求使用 MySQL：
1. 执行 database/grain_store.sql 建库（或由 SQLAlchemy 自动建表）；
2. 将 USE_MYSQL 改为 True 并修改用户名/密码；
也可通过环境变量 DATABASE_URL 直接覆盖数据库连接。
"""
import os

BASE_DIR = os.path.abspath(os.path.dirname(__file__))


class Config:
    SECRET_KEY = "grain-store-3d-visualization-secret-2026"

    # 是否使用 MySQL（毕业设计正式环境可设为 True）
    USE_MYSQL = False
    MYSQL_USER = "root"
    MYSQL_PASSWORD = "123456"
    MYSQL_HOST = "127.0.0.1"
    MYSQL_PORT = 3306
    MYSQL_DB = "grain_store"

    if os.environ.get("DATABASE_URL"):
        SQLALCHEMY_DATABASE_URI = os.environ["DATABASE_URL"]
    elif USE_MYSQL:
        SQLALCHEMY_DATABASE_URI = (
            f"mysql+pymysql://{MYSQL_USER}:{MYSQL_PASSWORD}"
            f"@{MYSQL_HOST}:{MYSQL_PORT}/{MYSQL_DB}?charset=utf8mb4"
        )
    else:
        SQLALCHEMY_DATABASE_URI = "sqlite:///" + os.path.join(BASE_DIR, "grain_store.db")

    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {"pool_pre_ping": True, "pool_recycle": 3600}

    # 模拟数据生成器开关与周期（秒）
    SIMULATOR_ENABLED = True
    SIMULATOR_INTERVAL = 6
    # 数据保留策略：
    # 最近 RECORDS_DETAIL_HOURS 小时保留 6 秒级明细（每台最多 RECORDS_KEEP_PER_DEVICE 条），
    # 更早的数据自动抽样为每 RECORDS_HISTORY_BUCKET_MINUTES 分钟一条，供 24 小时 / 7 天趋势使用。
    RECORDS_KEEP_PER_DEVICE = 4000
    RECORDS_DETAIL_HOURS = 6
    RECORDS_HISTORY_BUCKET_MINUTES = 30

    # Token 有效期（秒）：12 小时
    TOKEN_EXPIRES = 12 * 3600
