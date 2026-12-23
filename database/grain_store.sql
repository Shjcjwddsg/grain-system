-- =====================================================================
-- 浙江倍特储粮粮仓输送装卸设备运行状态三维可视化管理系统
-- MySQL 数据库建库脚本  grain_store.sql
-- 适用 MySQL 5.7+ / 8.0，字符集 utf8mb4
-- 说明：本系统默认使用 SQLite 零配置运行；正式环境执行本脚本建库后，
--       将 config.py 中 USE_MYSQL 改为 True（或设置环境变量 DATABASE_URL），
--       首次启动时 SQLAlchemy 会检查表结构；也可直接使用本脚本完成建库，
--       再运行 py -3 init_db.py 重建并写入模拟数据（脚本会 DROP 后重建）。
-- =====================================================================

DROP DATABASE IF EXISTS grain_store;
CREATE DATABASE grain_store DEFAULT CHARACTER SET utf8mb4 COLLATE utf8mb4_general_ci;
USE grain_store;

-- ---------------------------------------------------------------------
-- 1. 用户权限表 sys_user
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS sys_user;
CREATE TABLE sys_user (
    id            INT AUTO_INCREMENT PRIMARY KEY COMMENT '用户ID',
    username      VARCHAR(50)  NOT NULL UNIQUE COMMENT '登录账号',
    password_hash VARCHAR(255) NOT NULL COMMENT '密码哈希(werkzeug pbkdf2)',
    real_name     VARCHAR(50)  NOT NULL COMMENT '姓名',
    role          VARCHAR(20)  NOT NULL DEFAULT 'viewer'
                  COMMENT '角色：admin管理员/operator运维员/viewer浏览员',
    phone         VARCHAR(20)  DEFAULT NULL COMMENT '联系电话',
    enabled       TINYINT(1)   NOT NULL DEFAULT 1 COMMENT '是否启用：1是0否',
    created_at    DATETIME     DEFAULT CURRENT_TIMESTAMP COMMENT '创建时间'
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='用户权限表';

-- ---------------------------------------------------------------------
-- 2. 粮仓输送装卸设备信息表 device（设备台账）
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS device;
CREATE TABLE device (
    id           INT AUTO_INCREMENT PRIMARY KEY COMMENT '设备ID',
    device_code  VARCHAR(30)  NOT NULL UNIQUE COMMENT '设备编号',
    device_name  VARCHAR(80)  NOT NULL COMMENT '设备名称',
    device_type  VARCHAR(30)  NOT NULL
                 COMMENT '设备类型：belt_conveyor皮带输送机/bucket_elevator斗式提升机/unloader卸料装置',
    model_spec   VARCHAR(100) DEFAULT NULL COMMENT '型号规格',
    manufacturer VARCHAR(100) DEFAULT NULL COMMENT '生产厂家',
    warehouse    VARCHAR(100) NOT NULL COMMENT '安装粮仓位置',
    install_date DATE         DEFAULT NULL COMMENT '安装日期',
    rated_speed  DOUBLE       DEFAULT 0 COMMENT '额定转速/线速度(m/min)',
    pos_x        DOUBLE       DEFAULT 0 COMMENT '三维场景X坐标(米)',
    pos_z        DOUBLE       DEFAULT 0 COMMENT '三维场景Z坐标(米)',
    rotation_y   DOUBLE       DEFAULT 0 COMMENT '绕Y轴旋转角度(度)',
    status       VARCHAR(20)  NOT NULL DEFAULT 'normal'
                 COMMENT '运行状态：normal正常/warning预警/fault故障/stopped停机',
    remark       VARCHAR(255) DEFAULT NULL COMMENT '备注',
    created_at   DATETIME     DEFAULT CURRENT_TIMESTAMP COMMENT '建档时间',
    updated_at   DATETIME     DEFAULT CURRENT_TIMESTAMP ON UPDATE CURRENT_TIMESTAMP COMMENT '更新时间',
    INDEX idx_device_type (device_type),
    INDEX idx_device_status (status),
    INDEX idx_device_warehouse (warehouse)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='粮仓输送装卸设备信息表';

-- ---------------------------------------------------------------------
-- 3. 设备模拟运行数据表 run_record
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS run_record;
CREATE TABLE run_record (
    id           BIGINT AUTO_INCREMENT PRIMARY KEY COMMENT '记录ID',
    device_id    INT NOT NULL COMMENT '设备ID',
    speed        DOUBLE DEFAULT 0 COMMENT '实测转速/线速度(m/min)',
    temperature  DOUBLE DEFAULT 0 COMMENT '温度(℃)',
    load_rate    DOUBLE DEFAULT 0 COMMENT '负载率(%)',
    current_a    DOUBLE DEFAULT 0 COMMENT '电机电流(A)',
    status       VARCHAR(20) NOT NULL DEFAULT 'normal'
                 COMMENT '采集时刻状态：normal/warning/fault/stopped',
    collected_at DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '数据采集时间',
    remark       VARCHAR(255) DEFAULT NULL COMMENT '备注',
    INDEX idx_rr_device_time (device_id, collected_at),
    INDEX idx_rr_status (status),
    CONSTRAINT fk_rr_device FOREIGN KEY (device_id)
        REFERENCES device (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='设备模拟运行数据表';

-- ---------------------------------------------------------------------
-- 4. 异常告警记录表 alert_record
-- ---------------------------------------------------------------------
DROP TABLE IF EXISTS alert_record;
CREATE TABLE alert_record (
    id            INT AUTO_INCREMENT PRIMARY KEY COMMENT '告警ID',
    device_id     INT NOT NULL COMMENT '设备ID',
    alert_type    VARCHAR(30) NOT NULL
                  COMMENT '告警类型：温度超限/转速异常/负载过载/设备停机/皮带跑偏',
    alert_level   VARCHAR(20) NOT NULL DEFAULT 'warning'
                  COMMENT '告警级别：warning预警/fault故障',
    content       VARCHAR(255) NOT NULL COMMENT '告警内容',
    occurred_at   DATETIME NOT NULL DEFAULT CURRENT_TIMESTAMP COMMENT '告警发生时间',
    handled       TINYINT(1) NOT NULL DEFAULT 0 COMMENT '是否已处理：1是0否',
    handled_by    VARCHAR(50) DEFAULT NULL COMMENT '处理人',
    handle_remark VARCHAR(255) DEFAULT NULL COMMENT '处理说明',
    handled_at    DATETIME DEFAULT NULL COMMENT '处理时间',
    INDEX idx_ar_device (device_id),
    INDEX idx_ar_level (alert_level),
    INDEX idx_ar_handled (handled),
    INDEX idx_ar_time (occurred_at),
    CONSTRAINT fk_ar_device FOREIGN KEY (device_id)
        REFERENCES device (id) ON DELETE CASCADE
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4 COMMENT='异常告警记录表';

-- ---------------------------------------------------------------------
-- 初始账号（密码哈希由 init_db.py 重新生成；此处仅作结构参考，
-- 正式演示数据请运行 py -3 init_db.py 写入）
-- ---------------------------------------------------------------------
INSERT INTO sys_user (username, password_hash, real_name, role, phone) VALUES
('admin', '(由init_db.py生成)', '系统管理员', 'admin', '13800000001');

-- =====================================================================
-- E-R 关系说明：
--   sys_user  1 -- n alert_record（运维人员处理告警，逻辑关联 handled_by）
--   device    1 -- n run_record   （一台设备多条运行数据，外键 device_id，级联删除）
--   device    1 -- n alert_record （一台设备多条告警，外键 device_id，级联删除）
-- =====================================================================
