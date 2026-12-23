# -*- coding: utf-8 -*-
"""
数据库模型
对应任务书四类数据表：
1. sys_user            用户权限表
2. device              粮仓输送装卸设备信息表（设备台账）
3. run_record          设备模拟运行数据表
4. alert_record        异常告警记录表
"""
from datetime import datetime
from flask_sqlalchemy import SQLAlchemy
from werkzeug.security import generate_password_hash, check_password_hash

db = SQLAlchemy()

# ---------------- 业务字典 ----------------
# 设备类型
DEVICE_TYPES = {
    "belt_conveyor": "皮带输送机",
    "bucket_elevator": "斗式提升机",
    "unloader": "卸料装置",
}
# 设备运行状态（同时用于三维场景材质颜色：绿/黄/红/灰）
RUN_STATUS = {
    "normal": "正常",
    "warning": "预警",
    "fault": "故障",
    "stopped": "停机",
}
# 状态对应的十六进制颜色（三维场景/图表共用）
STATUS_COLOR = {
    "normal": "#22c55e",
    "warning": "#eab308",
    "fault": "#ef4444",
    "stopped": "#94a3b8",
}
# 告警类型
ALERT_TYPES = ["温度超限", "转速异常", "负载过载", "设备停机", "皮带跑偏"]
# 告警级别
ALERT_LEVELS = {"warning": "预警", "fault": "故障"}
# 用户角色
USER_ROLES = {"admin": "管理员", "operator": "运维员", "viewer": "浏览员"}
# 设备类型对应的 glb 模型文件
DEVICE_MODEL_FILE = {
    "belt_conveyor": "models/belt_conveyor.glb",
    "bucket_elevator": "models/bucket_elevator.glb",
    "unloader": "models/unloader.glb",
}
# 设备额定参数（模拟用）
DEVICE_RATED_SPEED = {
    "belt_conveyor": 120.0,   # 皮带线速度 m/min
    "bucket_elevator": 90.0,  # 提升带速 m/min
    "unloader": 60.0,         # 行走/卸料速度 m/min
}


class User(db.Model):
    """用户权限表"""
    __tablename__ = "sys_user"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    username = db.Column(db.String(50), nullable=False, unique=True, index=True, comment="登录账号")
    password_hash = db.Column(db.String(255), nullable=False, comment="密码哈希")
    real_name = db.Column(db.String(50), nullable=False, comment="姓名")
    role = db.Column(db.String(20), nullable=False, default="viewer", comment="角色:admin/operator/viewer")
    phone = db.Column(db.String(20), comment="联系电话")
    enabled = db.Column(db.Boolean, default=True, comment="是否启用")
    created_at = db.Column(db.DateTime, default=datetime.now, comment="创建时间")

    def set_password(self, raw):
        self.password_hash = generate_password_hash(raw)

    def check_password(self, raw):
        return check_password_hash(self.password_hash, raw)

    def to_dict(self):
        return {
            "id": self.id,
            "username": self.username,
            "real_name": self.real_name,
            "role": self.role,
            "role_name": USER_ROLES.get(self.role, self.role),
            "phone": self.phone or "",
            "enabled": self.enabled,
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else "",
        }


class Device(db.Model):
    """粮仓输送装卸设备信息表（设备台账）"""
    __tablename__ = "device"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    device_code = db.Column(db.String(30), nullable=False, unique=True, index=True, comment="设备编号")
    device_name = db.Column(db.String(80), nullable=False, comment="设备名称")
    device_type = db.Column(db.String(30), nullable=False, comment="设备类型")
    model_spec = db.Column(db.String(100), comment="型号规格")
    manufacturer = db.Column(db.String(100), comment="生产厂家")
    warehouse = db.Column(db.String(100), nullable=False, comment="安装粮仓位置")
    install_date = db.Column(db.Date, comment="安装日期")
    rated_speed = db.Column(db.Float, default=0, comment="额定转速/线速度")
    # 三维布局参数
    pos_x = db.Column(db.Float, default=0, comment="场景X坐标")
    pos_z = db.Column(db.Float, default=0, comment="场景Z坐标")
    rotation_y = db.Column(db.Float, default=0, comment="绕Y轴旋转角度(度)")
    status = db.Column(db.String(20), nullable=False, default="normal", comment="运行状态")
    remark = db.Column(db.String(255), comment="备注")
    created_at = db.Column(db.DateTime, default=datetime.now)
    updated_at = db.Column(db.DateTime, default=datetime.now, onupdate=datetime.now)

    records = db.relationship("RunRecord", backref="device", lazy="dynamic",
                              cascade="all, delete-orphan")
    alerts = db.relationship("AlertRecord", backref="device", lazy="dynamic",
                             cascade="all, delete-orphan")

    def to_dict(self, with_latest=False):
        data = {
            "id": self.id,
            "device_code": self.device_code,
            "device_name": self.device_name,
            "device_type": self.device_type,
            "device_type_name": DEVICE_TYPES.get(self.device_type, self.device_type),
            "model_spec": self.model_spec or "",
            "manufacturer": self.manufacturer or "",
            "warehouse": self.warehouse,
            "install_date": self.install_date.strftime("%Y-%m-%d") if self.install_date else "",
            "rated_speed": self.rated_speed or 0,
            "pos_x": self.pos_x,
            "pos_z": self.pos_z,
            "rotation_y": self.rotation_y,
            "status": self.status,
            "status_name": RUN_STATUS.get(self.status, self.status),
            "status_color": STATUS_COLOR.get(self.status, "#94a3b8"),
            "model_file": DEVICE_MODEL_FILE.get(self.device_type, ""),
            "remark": self.remark or "",
            "created_at": self.created_at.strftime("%Y-%m-%d %H:%M:%S") if self.created_at else "",
        }
        if with_latest:
            latest = self.records.order_by(RunRecord.collected_at.desc()).first()
            data["latest_record"] = latest.to_dict() if latest else None
        return data


class RunRecord(db.Model):
    """设备模拟运行数据表"""
    __tablename__ = "run_record"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    device_id = db.Column(db.Integer, db.ForeignKey("device.id", ondelete="CASCADE"),
                          nullable=False, index=True, comment="设备ID")
    speed = db.Column(db.Float, default=0, comment="实测转速/线速度")
    temperature = db.Column(db.Float, default=0, comment="温度(℃)")
    load_rate = db.Column(db.Float, default=0, comment="负载率(%)")
    current_a = db.Column(db.Float, default=0, comment="电机电流(A)")
    status = db.Column(db.String(20), nullable=False, default="normal", comment="采集时刻状态")
    collected_at = db.Column(db.DateTime, nullable=False, default=datetime.now, index=True,
                             comment="数据采集时间")
    remark = db.Column(db.String(255), comment="备注")

    def to_dict(self):
        return {
            "id": self.id,
            "device_id": self.device_id,
            "device_code": self.device.device_code if self.device else "",
            "device_name": self.device.device_name if self.device else "",
            "speed": round(self.speed, 1),
            "temperature": round(self.temperature, 1),
            "load_rate": round(self.load_rate, 1),
            "current_a": round(self.current_a, 1),
            "status": self.status,
            "status_name": RUN_STATUS.get(self.status, self.status),
            "collected_at": self.collected_at.strftime("%Y-%m-%d %H:%M:%S"),
            "remark": self.remark or "",
        }


class AlertRecord(db.Model):
    """异常告警记录表"""
    __tablename__ = "alert_record"

    id = db.Column(db.Integer, primary_key=True, autoincrement=True)
    device_id = db.Column(db.Integer, db.ForeignKey("device.id", ondelete="CASCADE"),
                          nullable=False, index=True, comment="设备ID")
    alert_type = db.Column(db.String(30), nullable=False, comment="告警类型")
    alert_level = db.Column(db.String(20), nullable=False, default="warning",
                            comment="告警级别:warning/fault")
    content = db.Column(db.String(255), nullable=False, comment="告警内容")
    occurred_at = db.Column(db.DateTime, nullable=False, default=datetime.now, index=True,
                            comment="告警发生时间")
    handled = db.Column(db.Boolean, default=False, comment="是否已处理")
    handled_by = db.Column(db.String(50), comment="处理人")
    handle_remark = db.Column(db.String(255), comment="处理说明")
    handled_at = db.Column(db.DateTime, comment="处理时间")

    def to_dict(self):
        return {
            "id": self.id,
            "device_id": self.device_id,
            "device_code": self.device.device_code if self.device else "",
            "device_name": self.device.device_name if self.device else "",
            "alert_type": self.alert_type,
            "alert_level": self.alert_level,
            "alert_level_name": ALERT_LEVELS.get(self.alert_level, self.alert_level),
            "content": self.content,
            "occurred_at": self.occurred_at.strftime("%Y-%m-%d %H:%M:%S"),
            "handled": self.handled,
            "handled_by": self.handled_by or "",
            "handle_remark": self.handle_remark or "",
            "handled_at": self.handled_at.strftime("%Y-%m-%d %H:%M:%S") if self.handled_at else "",
        }
