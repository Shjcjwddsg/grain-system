# -*- coding: utf-8 -*-
"""
模拟运行数据生成器（演示用，不对接现场硬件）。
后台守护线程按固定周期为每台设备生成一条模拟运行数据：
- normal  : 转速在额定值附近小幅波动，温度/负载正常；
- warning : 温度偏高或转速偏差/过载，持续若干周期后自动恢复；
- fault   : 超温/停转等故障，持续若干周期后自动恢复；
- stopped : 停机设备仅生成零转速记录。
进入异常状态的瞬间自动产生一条告警记录，与异常告警管理模块联动。
"""
import random
import threading
import time
from datetime import datetime, timedelta

from .models import db, Device, RunRecord, AlertRecord

# 设备异常状态剩余持续周期（内存态）
_pending_ticks = {}
# 历史抽样计数器：每 100 个采集周期执行一次历史数据抽样
_thin_counter = 0
# 采集写库互斥锁：后台采集线程与“立即采集”接口不能同时写库
_tick_lock = threading.Lock()
# 告警类型候选
_WARNING_TYPES = ["温度超限", "转速异常", "负载过载", "皮带跑偏"]
_FAULT_TYPES = ["温度超限", "设备停机", "转速异常"]


def _gen_metrics(device, status):
    """按状态生成一组模拟工况参数"""
    rated = device.rated_speed or 100.0
    if status == "normal":
        speed = rated * random.uniform(0.97, 1.03)
        temperature = random.uniform(36, 45)
        load_rate = random.uniform(45, 80)
        current_a = rated / 30.0 * (load_rate / 80.0) + random.uniform(-0.3, 0.3)
    elif status == "warning":
        kind = random.randint(0, 2)
        if kind == 0:  # 超温
            speed = rated * random.uniform(0.95, 1.02)
            temperature = random.uniform(56, 68)
        elif kind == 1:  # 转速异常
            speed = rated * random.choice([random.uniform(0.86, 0.91),
                                           random.uniform(1.09, 1.14)])
            temperature = random.uniform(45, 55)
        else:  # 过载
            speed = rated * random.uniform(0.92, 0.98)
            temperature = random.uniform(48, 58)
        load_rate = random.uniform(90, 106)
        current_a = rated / 30.0 * 1.2 + random.uniform(0, 0.8)
    elif status == "fault":
        kind = random.randint(0, 1)
        if kind == 0:  # 严重超温
            speed = rated * random.uniform(0.4, 0.7)
            temperature = random.uniform(72, 85)
        else:  # 停转
            speed = 0.0
            temperature = random.uniform(60, 72)
        load_rate = random.choice([0, random.uniform(110, 130)])
        current_a = random.choice([0.0, rated / 30.0 * 1.5])
    else:  # stopped
        speed = 0.0
        temperature = random.uniform(25, 32)
        load_rate = 0.0
        current_a = 0.0
    return round(max(speed, 0), 1), round(temperature, 1), round(load_rate, 1), round(max(current_a, 0), 1)


def _open_alert(device, status):
    """进入异常状态时自动生成一条告警（同设备同状态已有未处理告警则不重复）"""
    level = status
    exists = (AlertRecord.query.filter_by(device_id=device.id, handled=False)
              .filter(AlertRecord.alert_level == level).count())
    if exists:
        return
    if status == "warning":
        atype = random.choice(_WARNING_TYPES)
        content = f"{device.device_name}（{device.device_code}）出现{atype}预警，请及时检查"
    else:
        atype = random.choice(_FAULT_TYPES)
        content = f"{device.device_name}（{device.device_code}）发生{atype}故障，需立即处理"
    alert = AlertRecord(device_id=device.id, alert_type=atype, alert_level=level, content=content)
    db.session.add(alert)


def _tick(app):
    """单次采集周期（带锁，避免后台线程与手动采集并发写库）"""
    with _tick_lock:
        _run_tick(app)


def collect_once(app):
    """供传感系统“立即采集”调用：同步执行一个采集周期并写入数据端"""
    _tick(app)


def _run_tick(app):
    """单次模拟周期的实际逻辑"""
    with app.app_context():
        devices = Device.query.all()
        for d in devices:
            # 人工设置为停机的设备：只记录零转速，不自动改状态
            if d.status == "stopped":
                metrics = _gen_metrics(d, "stopped")
                db.session.add(RunRecord(device_id=d.id, speed=metrics[0], temperature=metrics[1],
                                         load_rate=metrics[2], current_a=metrics[3], status="stopped"))
                continue

            status = d.status
            if status in ("warning", "fault"):
                _pending_ticks.setdefault(d.id, random.randint(3, 6))
                _pending_ticks[d.id] -= 1
                if _pending_ticks[d.id] <= 0:  # 异常持续结束，自动恢复
                    status = "normal"
                    d.status = "normal"
                    _pending_ticks.pop(d.id, None)
            else:
                # 正常设备每周期约 6% 概率进入异常，其中故障约占 1/3
                if random.random() < 0.06:
                    status = "fault" if random.random() < 0.33 else "warning"
                    d.status = status
                    _pending_ticks[d.id] = random.randint(3, 6)
                    _open_alert(d, status)

            metrics = _gen_metrics(d, status)
            db.session.add(RunRecord(device_id=d.id, speed=metrics[0], temperature=metrics[1],
                                     load_rate=metrics[2], current_a=metrics[3], status=status))

        # 控制历史记录数量：近 detail_hours 小时保留高频明细（最多 keep 条），
        # 更早的数据按历史抽样保留，保证 24 小时 / 7 天趋势有连续数据又不无限膨胀。
        keep = app.config.get("RECORDS_KEEP_PER_DEVICE", 4000)
        detail_hours = app.config.get("RECORDS_DETAIL_HOURS", 6)
        bucket_minutes = app.config.get("RECORDS_HISTORY_BUCKET_MINUTES", 30)
        cutoff = datetime.now() - timedelta(hours=detail_hours)

        for d in devices:
            recent = d.records.filter(RunRecord.collected_at >= cutoff)
            if recent.count() > keep:
                overflow = (recent.order_by(RunRecord.collected_at.desc())
                            .offset(keep).all())
                for r in overflow:
                    db.session.delete(r)
        db.session.commit()

        # 历史数据抽样：每 100 个周期（约 10 分钟）执行一次，每个时间段只留一条
        global _thin_counter
        _thin_counter += 1
        if _thin_counter >= 100:
            _thin_counter = 0
            for d in devices:
                rows = (d.records.filter(RunRecord.collected_at < cutoff)
                        .order_by(RunRecord.collected_at.asc()).all())
                seen = set()
                for r in rows:
                    key = (r.collected_at.date(), r.collected_at.hour,
                           r.collected_at.minute // bucket_minutes)
                    if key in seen:
                        db.session.delete(r)
                    else:
                        seen.add(key)
            db.session.commit()


def _loop(app):
    interval = app.config.get("SIMULATOR_INTERVAL", 6)
    while True:
        try:
            time.sleep(interval)
            _tick(app)
        except Exception as e:  # 模拟线程任何异常都不能拖垮 Web 服务
            app.logger.warning("模拟数据生成周期异常: %s" % e)
            time.sleep(interval)


def start_simulator(app):
    t = threading.Thread(target=_loop, args=(app,), daemon=True)
    t.start()
    app.logger.info("模拟数据生成器已启动，周期 %s 秒" % app.config.get("SIMULATOR_INTERVAL"))
    return t
