# -*- coding: utf-8 -*-
"""
离线依赖安装脚本（等价于 pip install -r requirements.txt）

适用场景：pip 在受限环境（如企业终端、沙箱）无法创建/删除临时文件时，
直接下载 PyPI wheel 并解压到 .venv 的 site-packages。

运行：python scripts/install_deps.py
"""
import io
import json
import os
import re
import sys
import time
import urllib.request
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
SITE = os.path.join(ROOT, '.venv', 'Lib', 'site-packages')
CACHE = os.path.join(ROOT, 'wheels')

# 与 requirements.txt 对应（含传递依赖）
PKGS = [
    ('Flask', '3.0.3'), ('Werkzeug', '3.0.3'), ('Jinja2', '3.1.4'), ('itsdangerous', '2.2.0'),
    ('click', '8.1.7'), ('blinker', '1.8.2'), ('MarkupSafe', '2.1.5'),
    ('Flask-SQLAlchemy', '3.1.1'), ('SQLAlchemy', '2.0.35'), ('greenlet', '3.1.1'),
    ('typing_extensions', '4.12.2'),
    ('PyMySQL', '1.1.1'),
    ('pytest', '8.3.3'), ('iniconfig', '2.0.0'), ('packaging', '24.1'), ('pluggy', '1.5.0'),
    ('colorama', '0.4.6'),
    ('requests', '2.32.3'), ('urllib3', '2.2.3'), ('certifi', '2024.8.30'),
    ('idna', '3.10'), ('charset-normalizer', '3.4.0'),
]


def log(msg):
    print(msg, flush=True)


def fetch(url, timeout=180):
    req = urllib.request.Request(url, headers={'User-Agent': 'grain-system-installer/1.0'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read()


def pick_wheel(name, version):
    data = json.loads(fetch('https://pypi.org/pypi/%s/%s/json' % (name, version)).decode('utf-8'))
    files = [u for u in data['urls'] if u['filename'].endswith('.whl')]

    def score(fn):
        s = 0
        if re.search(r'-py3-none-any\.whl$', fn):
            s += 100
        if 'cp312' in fn and 'win_amd64' in fn:
            s += 90
        elif 'win_amd64' in fn:
            s += 60
        elif 'none-any' in fn:
            s += 50
        if 'manylinux' in fn or 'macosx' in fn:
            s -= 100
        return s

    files.sort(key=lambda u: score(u['filename']), reverse=True)
    if not files or score(files[0]['filename']) <= 0:
        raise RuntimeError('没有找到适用于 Windows/Python3.12 的 wheel：%s %s' % (name, version))
    return files[0]


def install(url, filename):
    path = os.path.join(CACHE, filename)
    if not os.path.exists(path):
        blob = fetch(url)
        with open(path, 'wb') as f:
            f.write(blob)
    with zipfile.ZipFile(path) as z:
        z.extractall(SITE)


def main():
    os.makedirs(CACHE, exist_ok=True)
    os.makedirs(SITE, exist_ok=True)
    log('安装目录：%s' % SITE)
    ok, fail = 0, []
    for name, ver in PKGS:
        try:
            t = time.time()
            u = pick_wheel(name, ver)
            install(u['url'], u['filename'])
            ok += 1
            log('[OK]   %-20s %-10s %.0fs' % (name, ver, time.time() - t))
        except Exception as e:
            fail.append((name, str(e)))
            log('[FAIL] %-20s %-10s %s' % (name, ver, e))
    log('\n完成：成功 %d / %d' % (ok, len(PKGS)))
    if fail:
        log('失败项：%s' % fail)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
