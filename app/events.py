# -*- coding: utf-8 -*-
"""
轻量级事件版本号总线。
- 任何数据库提交（设备台账、运行数据、告警等）都会让版本号 +1；
- SSE 推送接口轮询版本号，只有数据真正变化时才向前端推送，避免空轮询；
- 不依赖第三方库，线程安全。
"""
import threading

from sqlalchemy import event
from sqlalchemy.orm import Session

_lock = threading.Lock()
_version = 0


def bump():
    """数据发生变化，版本号 +1"""
    global _version
    with _lock:
        _version += 1


def current_version():
    """读取当前版本号"""
    with _lock:
        return _version


def _on_after_commit(session):
    bump()


def register_listeners():
    """监听所有 ORM 会话提交，数据落库后自动触发推送"""
    if not event.contains(Session, "after_commit", _on_after_commit):
        event.listen(Session, "after_commit", _on_after_commit)
