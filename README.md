# 浙江倍特储粮粮仓输送装卸设备运行状态三维可视化管理系统

> 基于 **Flask + Three.js** 的粮仓输送装卸设备运行状态三维可视化管理系统（毕业设计演示原型）。
> 全部业务数据为**人工构建的模拟数据集**，不对接粮仓现场硬件，不具备设备控制能力。

---

## 一、功能概览

| 模块 | 功能 |
|---|---|
| 用户与权限 | 登录认证（Token）、三角色（管理员/运维员/浏览员）、账号管理、改密 |
| 设备台账 | 设备增删改查、按关键字/类型/状态/粮仓筛选、分页、三维坐标维护 |
| 运行数据 | 分页查询、按设备/状态/时间过滤、手工录入（联动设备状态）、修改、删除 |
| 异常告警 | 告警登记（联动设备变黄/红）、处理（填写说明后联动恢复）、筛选、删除 |
| 数据看板 | 设备状态分布、类型分布、今日告警/采集量、趋势、设备温度排行 |
| 数据大屏 | 深色全屏大屏 `/screen`：KPI 卡片、状态环图、类型柱状图、24h 趋势、实时告警滚动、温度排行，3 秒自动刷新 |
| 历史趋势 | `/trends`：按设备与时间范围（6h/24h/7天）查看温度/转速/负载曲线与统计，导出 CSV；内置近 7 天模拟历史数据，切换时间范围时数据与图表随之变化 |
| 传感系统 | `/sensors`：12 台设备 × 4 类传感器（温度/转速/负载/电流）实时采集，经采集网关写入数据端并通过 SSE 推送；展示“传感器 → 采集网关 → 数据端 → 三维/大屏”数据链路、传感器实时读数与数据端最新记录，支持立即采集 |
| 三维监控 | 厂房场景（暖棕/麦黄配色）、三类设备模型、多光源与阴影、昼夜循环、色温/光强调节、室内灯具、设备运行动画、状态光柱、悬停提示、多标签信息面板、镜头预设、一键巡检、透视厂房、可选发光后期 |
| 实时推送 | SSE `/api/stream/scene` 与 `/api/stream/sensors`（数据变化即时推送，失败自动降级为轮询） |
| 数据导出 | 运行记录 CSV、告警记录 CSV（UTF-8 BOM，Excel 直接打开） |
| 界面 | 暖棕/麦黄主题、纯图标侧栏（悬停显示名称）、内联 SVG 图标库、图标按钮与纯图标表头、无分隔线卡片与表格 |

## 二、技术栈

| 层级 | 技术 |
|---|---|
| 后端 | Python 3.12 + Flask 3.0 + Flask-SQLAlchemy 3.1 + itsdangerous（Token）+ 原生 SSE |
| 数据库 | SQLite（默认，零配置演示） / MySQL 8.0（`database/grain_store.sql`，切换 `USE_MYSQL=True`） |
| 前端 | 原生 JS + Three.js r160（ES Module + importmap）+ OrbitControls + GLTFLoader + CSS2DRenderer + EffectComposer/UnrealBloomPass + ECharts |
| 模型 | trimesh 程序化生成 glTF 2.0（.glb）设备模型 |
| 测试 | pytest（84 项自动化）+ 104 项手工功能用例 + 51 项冒烟测试 |

## 三、运行环境搭建

### 方式 A：常规 pip 安装

```bash
cd grain_system
py -3 -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

### 方式 B：受限环境（pip 无法使用）——本项目当前采用的方式

部分企业终端/沙箱会禁止 pip 在临时目录创建或删除文件（报 `PermissionError` 并卡住）。
此时执行离线安装脚本，直接下载 wheel 解压到 `.venv`：

```bash
cd grain_system
py -3 -m venv .venv
.venv\Scripts\python.exe scripts\install_deps.py
```

脚本会把 22 个依赖（Flask、SQLAlchemy、PyMySQL、pytest 等）安装到
`.venv\Lib\site-packages`，并缓存 wheel 到 `grain_system/wheels/`。

### 初始化数据库

```bash
.venv\Scripts\python.exe init_db.py
```

输出示例：

```
数据表重建完成。
演示账号创建完成：admin/admin123、operator1/oper123、viewer1/view123
设备台账创建完成：共 12 台（皮带输送机6、斗式提升机4、卸料装置2）
历史运行数据回填完成：12台 × 90条；历史及当前告警共生成约18条。
```

### 启动

```bash
.venv\Scripts\python.exe run.py
```

访问：

- 管理后台：<http://127.0.0.1:5000/login>
- 三维监控：<http://127.0.0.1:5000/viewer>

| 账号 | 密码 | 角色 | 权限 |
|---|---|---|---|
| admin | admin123 | 系统管理员 | 全部 |
| operator1 | oper123 | 运维员 | 台账/运行数据/告警维护，不可删设备、不可管账号 |
| viewer1 | view123 | 浏览员 | 只读 |

## 四、测试与验证

```bash
# 1) 自动化测试（84 项：离线单元测试 + 在线接口测试）
.venv\Scripts\python.exe -m pytest tests -q

# 2) 接口/页面/三维资源冒烟测试（需先启动服务）
.venv\Scripts\python.exe scripts\smoke_test.py

# 3) 后台数据 ↔ 三维场景联动验证
.venv\Scripts\python.exe scripts\e2e_linkage.py

# 4) MySQL 建库脚本与 ORM 模型一致性校验
.venv\Scripts\python.exe scripts\check_schema.py

# 5) 代码规模与注释率统计
.venv\Scripts\python.exe scripts\count_lines.py
```

实测结果（本机）：

| 指标 | 实测 | 任务书要求 |
|---|---|---|
| 自动化测试 | 84 项全部通过 | ≥40 项功能用例（另有 104 项手工用例） |
| 冒烟测试 | 46 项全部通过 | — |
| 管理页面响应 | 6–24 ms | ≤2 s |
| 三维静态资源 | 6–221 ms/个，合计约 3.4 MB | ≤10 s 加载完成 |
| 设备数量 | 12 台 | ≥10 台 |
| 源代码 | 7900+ 行（有效代码 7100+ 行） | ≥1000 行 |

## 五、切换 MySQL（正式环境）

1. 安装 MySQL 8.0，执行建库脚本：

```bash
mysql -uroot -p < database/grain_store.sql
```

2. 修改 `config.py`：

```python
USE_MYSQL = True
MYSQL_USER = "root"
MYSQL_PASSWORD = "你的密码"
MYSQL_HOST = "127.0.0.1"
MYSQL_PORT = 3306
MYSQL_DB = "grain_store"
```

3. 重新初始化并启动：

```bash
.venv\Scripts\python.exe init_db.py
.venv\Scripts\python.exe run.py
```

也可用环境变量覆盖：`set DATABASE_URL=mysql+pymysql://root:pwd@127.0.0.1:3306/grain_store?charset=utf8mb4`

> `scripts/check_schema.py` 可验证建库脚本与 ORM 模型字段完全一致（当前 4 张表 43 个字段一致）。

## 六、三维场景操作

| 操作 | 效果 |
|---|---|
| 左键拖拽 | 旋转视角 |
| 右键拖拽 | 平移视角 |
| 滚轮 | 缩放 |
| 单击设备 | Raycaster 拾取 → 相机聚焦 + 信息面板（档案 / 实时 / 趋势 / 告警 四个标签） |
| 悬停设备 | 浅蓝包围框 + 浮动提示（编号、名称、状态、温度、转速） |
| 右侧列表 | 搜索、状态筛选、点击聚焦并高亮 |
| 顶部按钮 | 复位 / 自动旋转 / 透视厂房 / 光效 / 刷新数据 / 视角预设（全景、俯视、皮带线、提升机） / 一键巡检 |
| 键盘快捷键 | `1-4` 切换视角，`R` 复位，`I` 巡检，`L` 灯光面板，`A` 动画开关，`Esc` 关闭面板，空格 自动旋转 |
| 设备动画 | 皮带滚筒旋转 + 粮粒沿皮带连续输送；提升机料斗上下循环（正面剖视可见）；卸料车轮转动 + 犁刀/溜管摆动；按实时转速驱动，故障/停机停止 |
| 状态色 | 绿=正常、黄=预警、红=故障、灰=停机；异常设备自发光脉动 + 顶部状态光柱/光晕 |
| 联动 | SSE 实时推送（数据变化 1 秒内更新），失败自动降级为 5 秒轮询，右上角显示当前模式 |
| 透视厂房 | 屋顶、墙体、钢架变半透明，便于俯视厂房内部 |
| 灯光/昼夜 | 工具栏“灯光”(快捷键 L)：时间滑块 0-24、清晨/正午/黄昏/夜晚预设、色温 2500-7000K、光强 30%-200%、昼夜自动循环（约 4 分钟一天） |
| 动画开关 | 左上角“设备动画”开关（快捷键 A）：一键暂停/恢复全部设备运行动画，状态保存在浏览器本地 |

## 七、目录结构

```
grain_system/
├── app/
│   ├── __init__.py            # 应用工厂、蓝图注册、全局异常处理、模拟器启动
│   ├── models.py              # 四张数据表 + 业务字典（类型/状态/颜色/告警类型）
│   ├── utils.py               # 统一响应、Token 鉴权装饰器、参数解析
│   ├── simulator.py           # 后台采集线程（6 秒/次，模拟传感网关写库）
│   ├── sensors.py             # 传感系统：48 个传感器定义、阈值判断、实时快照
│   ├── blueprints/
│   │   ├── auth.py            # 登录、个人信息、用户管理、改密
│   │   ├── devices.py         # 设备台账 CRUD、设备运行记录、历史趋势
│   │   ├── records.py         # 运行数据 CRUD、CSV 导出
│   │   ├── alerts.py          # 告警 CRUD + 处理联动、CSV 导出
│   │   ├── dashboard.py       # 看板统计、趋势、排行、三维场景数据
│   │   ├── sensors.py         # 传感系统接口（/api/sensors、立即采集）
│   │   ├── stream.py          # SSE 实时推送（/api/stream/scene、/api/stream/sensors）
│   │   └── pages.py           # 页面路由
│   ├── events.py              # 数据变化版本号事件总线（驱动 SSE 推送）
│   ├── static/
│   │   ├── css/style.css
│   │   ├── js/common.js       # Auth / API / Toast / 分页
│   │   ├── js/icons.js        # 内联 SVG 图标库
│   │   ├── js/admin/*.js      # 各管理页面逻辑（含 sensors.js 传感系统）
│   │   ├── js/viewer/main.js  # Three.js 场景（厂房、设备、动画、拾取、SSE、巡检）
│   │   ├── js/screen.js       # 全屏数据大屏
│   │   ├── vendor/three/      # Three.js r160 + OrbitControls/GLTFLoader/CSS2DRenderer + 后期处理
│   │   └── models/*.glb       # 3 类设备模型（24–40 KB）
│   └── templates/             # 10 个页面模板（含 screen.html / trends.html / sensors.html）
├── database/grain_store.sql   # MySQL 建库脚本（4 表 + 索引 + 注释）
├── docs/
│   ├── 需求对照表.md           # 任务书要求 ↔ 实现 ↔ 验证证据
│   └── 核心代码摘录.md         # 注释率 ≥50% 的核心代码
├── scripts/
│   ├── generate_models.py     # 程序化生成 glb 模型
│   ├── install_deps.py        # 受限环境离线安装依赖
│   ├── check_schema.py        # MySQL 脚本与 ORM 一致性校验
│   ├── e2e_linkage.py         # 后台数据 ↔ 三维场景联动联调
│   ├── smoke_test.py          # 端到端冒烟测试
│   └── count_lines.py         # 代码规模统计
├── tests/
│   ├── test_api.py            # 在线接口测试（22 项，需启动服务）
│   ├── test_offline.py        # 离线单元测试（62 项，临时 SQLite）
│   └── 功能测试用例.md         # 104 项手工用例
├── config.py                  # 配置（SQLite/MySQL 切换）
├── init_db.py                 # 建表 + 模拟数据集
├── run.py                     # 启动入口
└── requirements.txt
```

## 八、关键实现说明

1. **Token 鉴权**：`itsdangerous.URLSafeTimedSerializer` 签发，默认 12 小时有效；支持 `Authorization: Bearer`。
2. **角色权限**：`@login_required("admin", "operator")` 装饰器统一校验，越权返回 403。
3. **数据模拟**：`simulator.py` 后台线程每 6 秒为每台设备生成一条运行数据；正常设备 6% 概率进入异常，异常持续 3–6 个周期后自动恢复并落库告警。
4. **三维状态色**：`renderer.toneMapping = NoToneMapping` 避免色调映射改变红/黄/绿语义色；每台设备材质独立克隆，互不影响。
5. **拾取防误触**：按下/抬起位移 < 6px 才判定为点击，避免旋转拖拽时误弹面板。
6. **性能**：单场景 12 台低面数模型 + 1 个阴影光源；提供 FPS 实时显示；静态资源本地化，无外网依赖。
7. **传感系统**：`app/sensors.py` 定义每台设备的温度/转速/负载/电流 4 类传感器；`simulator.py` 采集线程每 6 秒采样一次并聚合写入 `run_record`（数据端），入库后由 `events.py` 版本号触发 SSE 推送；`/api/sensors` 返回传感器清单 + 最新读数 + 数据端最新记录，`POST /api/sensors/sample` 可手动立即采集；页面 `/sensors` 展示“传感器 → 采集网关 → 数据端 → 三维/大屏”链路，传感器状态按单项阈值判定（温度超限、转速偏差/停转、负载过载、电流异常等）。

## 九、常见问题

**Q：`python run.py` 报 `ModuleNotFoundError: No module named 'flask'`？**
A：依赖未安装。执行 `scripts/install_deps.py`（受限环境）或 `pip install -r requirements.txt`。

**Q：`pip install` 卡住/报 `PermissionError: ... pip-unpack ...`？**
A：pip 需要可删除的临时目录，受限终端常被策略禁止。改用 `scripts/install_deps.py` 直接解压 wheel。

**Q：三维页面黑屏？**
A：F12 检查 `/static/vendor/three/` 与 `/static/models/*.glb` 是否 404；确认已登录（未登录会跳转 `/login`）。

**Q：pytest 报连接失败？**
A：`tests/test_api.py` 需要服务已启动；`tests/test_offline.py` 使用临时数据库，无需服务。

**Q：历史趋势页切换 6 小时 / 24 小时 / 7 天后只有末尾一段数据？**
A：说明当前数据库只有最近几个小时的记录。重新执行 `.venv\Scripts\python.exe init_db.py` 会重建数据库并回填近 7 天历史数据（**注意会清空现有的手工录入数据**）。日常运行时模拟器会自动保留近 6 小时明细，更早数据按 30 分钟抽样，无需手动维护。

## 十、优化版更新（2026-12）

1. **三维视觉**：渐变天空背景、补光/轮廓光、可选 UnrealBloomPass 发光后期（工具栏可开关）。
2. **设备动画**：皮带滚筒旋转与粮粒移动、提升机料斗循环、卸料车轮转动；速度随实时转速变化，故障/停机自动停止。
3. **状态强化**：异常设备顶部增加竖向状态光柱与光晕（黄/红脉动），与材质自发光、地面光环、标签颜色共同区分状态。
4. **交互升级**：悬停高亮框与提示、信息面板四个标签页（档案/实时/趋势/告警）、趋势图、镜头预设、键盘快捷键、透视厂房、右侧列表搜索与状态筛选。
5. **一键巡检**：镜头依次聚焦预警/故障设备并弹出详情，顶部显示巡检进度，可随时停止。
6. **实时推送**：新增 SSE 接口 `/api/stream/scene`，数据库提交后立即推送最新场景数据；断线自动重连，失败降级为 5 秒轮询。
7. **数据大屏**：新增 `/screen` 深色全屏大屏（KPI、状态环图、类型柱状图、24h 趋势、实时告警、温度排行），3 秒刷新，支持全屏。
8. **历史趋势与导出**：新增 `/trends` 页面与 `/api/devices/<id>/history` 接口；新增运行记录/告警记录 CSV 导出（UTF-8 BOM）。
9. **测试**：自动化用例 56 → 84 项，冒烟测试 33 → 51 项，手工用例 42 → 104 项。
10. **灯光与氛围**：由单一平行光升级为“太阳/月光/天空环境光/补光/轮廓光/室内吊灯”多光源体系；实现 24 小时昼夜变化（天空渐变、日月东升西落、夜间吊灯自动点亮）；提供时间、色温、光照强度调节与时段预设；整体配色改为暖棕 + 麦黄主题（后台、大屏、三维场景统一）。
11. **设备运行动画增强**：皮带输送机（滚筒转动 + 粮粒沿皮带连续输送）、斗式提升机（料斗上下循环，机壳正面剖视可见）、卸料装置（车轮转动 + 犁刀/溜管摆动）；左上角新增“设备动画”总开关（运行中/已暂停，可快捷键 A，状态本地保存）。
12. **7 天历史数据与趋势修复**：初始化脚本改为回填近 7 天数据（近 3 小时每 2 分钟一条，更早每 30 分钟一条，含昼夜温度变化与历史告警）；模拟器改为“近 6 小时保留 6 秒级明细 + 更早按 30 分钟抽样（每台最多 4000 条）”，不再只保留 300 条（约 30 分钟）导致 24 小时/7 天趋势只有末尾一段；历史趋势页切换 6h/24h/7天时接口按范围返回不同数据，图表与统计随之变化；看板趋势改为数据库端按时间桶聚合，24 小时全部时间桶有数据。
13. **传感系统**：新增 `/sensors` 页面与 `/api/sensors`、`/api/sensors/sample`、`/api/stream/sensors` 接口；每台设备 4 类传感器（温度/转速/负载/电流），采集网关每 6 秒采样并写入数据端，通过 SSE 实时推送到传感页面、大屏、看板与三维场景；页面展示数据链路动画、传感器实时读数卡片与数据端最新记录，支持按类型/状态/关键字筛选和“立即采集”手动触发。
14. **UI 二次精简**：侧边导航改为纯图标栏（悬停显示名称）；设备台账、运行数据、告警表头的数值列改为纯图标（悬停显示单位/说明）；新增、登记、录入、立即采集、大屏等按钮改为图标按钮；表格去掉行/表头分隔线改用浅底色与斑马纹，卡片去边框；登录页、传感页与三维设备列表进一步精简文案。

---

作者：苏杭嘉  
指导教师：吴凡（教授）
