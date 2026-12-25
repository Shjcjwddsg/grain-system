# -*- coding: utf-8 -*-
"""
数据库初始化与模拟业务数据集构建脚本
运行：py -3 init_db.py
功能：
1. 重建全部数据表；
2. 创建 3 个不同角色的演示账号；
3. 创建 16 台粮仓输送装卸设备（6 台皮带机 + 4 台提升机 + 6 台卸料小车）；
4. 回填近 7 天的模拟运行数据（近 3 小时每 2 分钟、更早每 30 分钟）与历史告警；
5. 预置 1 台预警、1 台故障设备及其未处理告警。
"""
import math
import random
from datetime import datetime, timedelta

from app import create_app
from app.models import (db, User, Device, RunRecord, AlertRecord,
                        DEVICE_RATED_SPEED)

# 16 台设备台账：编号、名称、类型、型号、厂家、安装位置、坐标、朝向
# 布局为方案 C（中央双塔式）：1号/2号提升机在中央通道前段（x=±4, z=4.5），3号/中转提升机在后段（x=±4, z=-4.5）；
# 6 条皮带按仓区横向/纵向布置；每条皮带出料末端各配 1 台卸料小车（UL-001 ~ UL-006）。
DEVICES = [
    ("PD-001", "1号仓进料皮带输送机", "belt_conveyor", "B800×60m", "河南粮机集团",
     "1号平房仓进料区", -9.0, 4.5, 0),
    ("PD-002", "1号仓中转皮带输送机", "belt_conveyor", "B650×5.8m", "河南粮机集团",
     "1号平房仓中转区", -4.0, 9.0, 90),
    ("PD-003", "2号仓进料皮带输送机", "belt_conveyor", "B800×60m", "郑州粮机股份",
     "2号平房仓进料区", 9.0, 4.5, 0),
    ("PD-004", "2号仓出料皮带输送机", "belt_conveyor", "B650×60m", "郑州粮机股份",
     "2号平房仓出料区", 4.0, 9.0, 90),
    ("PD-005", "3号仓入仓皮带输送机", "belt_conveyor", "B800×60m", "无锡布勒机械",
     "3号平房仓入仓区", -9.0, -4.5, 0),
    ("PD-006", "中转仓出库皮带输送机", "belt_conveyor", "B1000×60m", "无锡布勒机械",
     "中转仓出库区", 9.0, -4.5, 0),
    ("TS-001", "1号仓斗式提升机", "bucket_elevator", "TDTG26/23-18m", "河南粮机集团",
     "1号平房仓提升塔", -4.0, 4.5, 0),
    ("TS-002", "2号仓斗式提升机", "bucket_elevator", "TDTG36/28-22m", "郑州粮机股份",
     "2号平房仓提升塔", 4.0, 4.5, 0),
    ("TS-003", "3号仓斗式提升机", "bucket_elevator", "TDTG26/23-18m", "无锡布勒机械",
     "3号平房仓提升塔", -4.0, -4.5, 0),
    ("TS-004", "中转仓斗式提升机", "bucket_elevator", "TDTG40/28-25m", "江苏牧羊集团",
     "中转仓提升塔", 4.0, -4.5, 0),
    ("UL-001", "1号仓移动式卸料小车", "unloader", "QLX-650", "江苏牧羊集团",
     "1号平房仓中转皮带末端", -4.4, 13.05, 0),
    ("UL-002", "2号仓移动式卸料小车", "unloader", "QLX-800", "河南粮机集团",
     "2号平房仓出料皮带末端", 4.4, 13.05, 0),
    ("UL-003", "1号仓进料皮带卸料小车", "unloader", "QLX-650", "江苏牧羊集团",
     "1号平房仓进料皮带末端", -13.2, 4.5, 90),
    ("UL-004", "2号仓进料皮带卸料小车", "unloader", "QLX-800", "河南粮机集团",
     "2号平房仓进料皮带末端", 13.2, 4.5, 270),
    ("UL-005", "3号仓入仓皮带卸料小车", "unloader", "QLX-650", "无锡布勒机械",
     "3号平房仓入仓皮带末端", -13.2, -4.5, 90),
    ("UL-006", "中转仓出库皮带卸料小车", "unloader", "QLX-800", "无锡布勒机械",
     "中转仓出库皮带末端", 13.2, -4.5, 270),
]

USERS = [
    ("admin", "admin123", "系统管理员", "admin", "13800000001"),
    ("operator1", "oper123", "王运维", "operator", "13800000002"),
    ("viewer1", "view123", "李浏览", "viewer", "13800000003"),
]


def reset_database():
    db.drop_all()
    db.create_all()
    print("数据表重建完成。")


def seed_users():
    for username, pwd, name, role, phone in USERS:
        u = User(username=username, real_name=name, role=role, phone=phone, enabled=True)
        u.set_password(pwd)
        db.session.add(u)
    db.session.commit()
    print("演示账号创建完成：admin/admin123、operator1/oper123、viewer1/view123")


def seed_devices():
    objs = []
    install = datetime(2023, 6, 18).date()
    for code, name, dtype, spec, maker, wh, x, z, ry in DEVICES:
        d = Device(device_code=code, device_name=name, device_type=dtype, model_spec=spec,
                   manufacturer=maker, warehouse=wh, install_date=install,
                   rated_speed=DEVICE_RATED_SPEED[dtype],
                   pos_x=x, pos_z=z, rotation_y=ry, status="normal",
                   remark="模拟设备，未对接现场硬件")
        db.session.add(d)
        objs.append(d)
    db.session.commit()
    print("设备台账创建完成：共 %d 台（皮带输送机6、斗式提升机4、卸料小车6）" % len(objs))
    return objs


def seed_history(devices):
    """回填近 7 天的模拟运行数据：
    - 近 3 小时：每 2 分钟一条（细粒度，用于 6 小时趋势与实时联动）；
    - 3 小时之前至 7 天前：每 30 分钟一条（粗粒度，用于 24 小时 / 7 天趋势）；
    - 异常时段同步写入已处理的历史告警。
    """
    now = datetime.now().replace(second=0, microsecond=0)
    admin = User.query.filter_by(username="admin").first()
    alert_count = 0

    def make_metrics(rated, status, hour, offset):
        """按状态与时段生成一组模拟工况（温度带昼夜变化）"""
        diurnal = 3.2 * math.sin((hour - 9) / 24.0 * 2 * math.pi)
        base_temp = 40.0 + diurnal + offset + random.uniform(-1.2, 1.2)
        if status == "normal":
            speed = rated * random.uniform(0.97, 1.03)
            temp = base_temp
            load = random.uniform(45, 80)
        elif status == "warning":
            speed = rated * random.uniform(0.88, 0.95)
            temp = base_temp + random.uniform(12, 22)
            load = random.uniform(90, 105)
        else:
            speed = random.choice([0, rated * 0.5])
            temp = base_temp + random.uniform(25, 40)
            load = random.uniform(110, 130)
        current = rated / 30.0 * (load / 80.0) + random.uniform(-0.3, 0.3)
        return (round(max(speed, 0), 1), round(temp, 1),
                round(load, 1), round(max(current, 0), 1))

    for idx, d in enumerate(devices):
        rated = d.rated_speed
        offset = (idx % 4) * 0.8
        # ---------- 7 天粗粒度：每 30 分钟一条 ----------
        t = now - timedelta(days=7)
        end_coarse = now - timedelta(hours=3)
        anomaly_left = 0
        prev_status = "normal"
        while t < end_coarse:
            if anomaly_left > 0:
                status = random.choice(["warning", "fault"])
                anomaly_left -= 1
            elif random.random() < 0.008:
                status = random.choice(["warning", "fault"])
                anomaly_left = random.randint(2, 5)
            else:
                status = "normal"
            speed, temp, load, current = make_metrics(
                rated, status, t.hour + t.minute / 60.0, offset)
            db.session.add(RunRecord(
                device_id=d.id, speed=speed, temperature=temp, load_rate=load,
                current_a=current, status=status, collected_at=t, remark="历史趋势采样"))
            if status in ("warning", "fault") and prev_status == "normal":
                atype = random.choice(["温度超限", "转速异常", "负载过载", "皮带跑偏"])
                db.session.add(AlertRecord(
                    device_id=d.id, alert_type=atype, alert_level=status,
                    content=f"{d.device_name}（{d.device_code}）发生{atype}，已现场处理",
                    occurred_at=t, handled=True, handled_by=admin.real_name,
                    handle_remark="现场检查并复位，设备恢复正常",
                    handled_at=t + timedelta(minutes=15)))
                alert_count += 1
            prev_status = status
            t += timedelta(minutes=30)

        # ---------- 近 3 小时细粒度：每 2 分钟一条 ----------
        start = now - timedelta(hours=3)
        steps = int((now - start).total_seconds() // 120)
        anomaly_steps = set()
        for _ in range(random.randint(0, 2)):
            s0 = random.randint(10, steps - 12)
            anomaly_steps.update(range(s0, s0 + random.randint(3, 5)))

        for k in range(steps):
            ts = start + timedelta(minutes=2 * k)
            is_last = (k == steps - 1)
            if is_last and d.device_code == "PD-003":
                status = "warning"
            elif is_last and d.device_code == "TS-002":
                status = "fault"
            elif k in anomaly_steps:
                status = random.choice(["warning", "fault"])
            else:
                status = "normal"
            speed, temp, load, current = make_metrics(
                rated, status, ts.hour + ts.minute / 60.0, offset)
            db.session.add(RunRecord(
                device_id=d.id, speed=speed, temperature=temp, load_rate=load,
                current_a=current, status=status, collected_at=ts))
            if status in ("warning", "fault") and (k - 1) not in anomaly_steps and not is_last:
                atype = random.choice(["温度超限", "转速异常", "负载过载", "皮带跑偏"])
                db.session.add(AlertRecord(
                    device_id=d.id, alert_type=atype, alert_level=status,
                    content=f"{d.device_name}（{d.device_code}）发生{atype}，已现场处理",
                    occurred_at=ts, handled=True, handled_by=admin.real_name,
                    handle_remark="现场检查并复位，设备恢复正常",
                    handled_at=ts + timedelta(minutes=15)))
                alert_count += 1

    # 预置当前未处理告警：PD-003 预警、TS-002 故障
    pd3 = next(d for d in devices if d.device_code == "PD-003")
    ts2 = next(d for d in devices if d.device_code == "TS-002")
    pd3.status = "warning"
    ts2.status = "fault"
    db.session.add(AlertRecord(device_id=pd3.id, alert_type="温度超限", alert_level="warning",
                               content=f"{pd3.device_name}（PD-003）驱动电机温度达到65.8℃，超过预警阈值60℃",
                               occurred_at=now - timedelta(minutes=4)))
    db.session.add(AlertRecord(device_id=ts2.id, alert_type="转速异常", alert_level="fault",
                               content=f"{ts2.device_name}（TS-002）提升带转速突降为0，疑似断带或电机跳闸",
                               occurred_at=now - timedelta(minutes=2)))
    db.session.commit()
    coarse_steps = int(((now - timedelta(hours=3)) - (now - timedelta(days=7))).total_seconds() // 1800)
    print(f"历史运行数据回填完成：{len(devices)}台 × （近7天每30分钟{coarse_steps}条 + 近3小时每2分钟90条）；"
          f"历史及当前告警共生成约{alert_count + 2}条。")


def main():
    app = create_app(run_simulator=False)
    with app.app_context():
        random.seed(20261014)  # 固定随机种子，保证数据集可复现
        reset_database()
        seed_users()
        devices = seed_devices()
        seed_history(devices)
        print("\n初始化完成！可运行 py -3 run.py 启动系统，浏览器访问 http://127.0.0.1:5000")


if __name__ == "__main__":
    main()
