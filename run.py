# -*- coding: utf-8 -*-
"""系统启动入口：py -3 run.py，浏览器访问 http://127.0.0.1:5000"""
from app import create_app

app = create_app()

if __name__ == "__main__":
    # 绑定 127.0.0.1，避免局域网/容器预览工具无法访问
    app.run(host="127.0.0.1", port=5000, debug=True)
