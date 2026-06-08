# 充电枪插拔次数与电池包热告警上报服务

公交总站充电枪插拔次数与电池包热告警独立上报服务，支持插拔登记、告警检测、限用管理等功能。

## 快速启动

### Docker 一键启动

```bash
docker-compose up -d --build
```

服务启动后访问：
- API 文档：http://localhost:8000/docs
- 健康检查：http://localhost:8000/

### 停止服务

```bash
docker-compose down
```

## 业务规则

| 规则项 | 判定条件 | 处置 |
|--------|----------|------|
| 频繁插拔 | 同一枪 **10分钟内** 插拔次数 **≥4次** | 记录「频繁插拔」告警 |
| 热告警 | 任意一次电池包表面温度 **≥52℃** | 记录「热告警」 |
| 限用状态 | **24小时内** 同时出现「频繁插拔」与「热告警」 | 该枪进入「限用」状态，**拒绝新的插拔登记** |

> 限用状态需运维人员手动解除，解除后告警记录清零。

## API 接口

### 1. 插拔登记

```http
POST /api/plug
Content-Type: application/json

{
    "gun_id": "GUN-001",
    "event_time": "2024-01-15T10:30:00",
    "plug_type": "插",
    "temperature": 38.5
}
```

| 字段 | 类型 | 说明 |
|------|------|------|
| gun_id | string | 充电枪编号 |
| event_time | datetime | 事件发生时间（ISO 8601） |
| plug_type | string | 插拔类型：`插` 或 `拔` |
| temperature | float | 电池包表面温度（℃） |

### 2. 枪状态查询

```http
GET /api/gun/{gun_id}
```

### 3. 限用解除（运维操作）

```http
POST /api/gun/{gun_id}/unrestrict
```

### 4. 限用枪列表

```http
GET /api/guns/restricted
```

---

## 限用期间收到插拔上报的返回约定

### 核心约定

**当充电枪处于「限用」状态时，收到新的插拔上报将：**

1. **拒绝登记**：插拔事件不会被写入数据库
2. **明确返回**：HTTP 状态码 200（正常响应），响应体中 `success=false`
3. **状态标识**：`gun_restricted=true`，并携带 `restriction_reason` 说明限用原因

### 响应格式

```json
{
    "success": false,
    "message": "充电枪 GUN-004 处于限用状态，拒绝新的插拔登记",
    "event": null,
    "triggered_alerts": [],
    "gun_restricted": true,
    "restriction_reason": "24小时内同时出现频繁插拔与热告警（频繁插拔@2024-01-15 07:00:00，热告警@2024-01-15 07:09:00）"
}
```

### 字段说明

| 字段 | 类型 | 限用状态时值 | 说明 |
|------|------|-------------|------|
| success | boolean | `false` | 操作未成功 |
| message | string | 拒绝登记提示 | 人类可读的错误信息 |
| event | object | `null` | 不返回事件数据 |
| triggered_alerts | array | `[]` | 不触发新告警 |
| **gun_restricted** | boolean | **`true`** | **关键标识：枪处于限用状态** |
| **restriction_reason** | string | 限用原因描述 | **关键信息：说明为何被限用** |

### 调用方处理建议

```javascript
// 伪代码示例
const response = await fetch('/api/plug', { ... });
const result = await response.json();

if (result.gun_restricted) {
    // 该枪已限用，前端应禁用该枪的所有操作
    showRestrictedWarning(result.restriction_reason);
    disableGunOperations(result.gun_id);
    notifyMaintenance(result.gun_id);
} else if (!result.success) {
    // 其他错误（如枪不存在）
    showError(result.message);
} else {
    // 登记成功
    if (result.triggered_alerts.length > 0) {
        showAlerts(result.triggered_alerts);
    }
}
```

---

## 演示数据说明

启动后自动初始化 5 把充电枪，状态如下：

| 枪号 | 桩位 | 状态 | 说明 |
|------|------|------|------|
| GUN-001 | STA-01 | 正常 | 无告警历史 |
| GUN-002 | STA-01 | 正常 | 有频繁插拔记录，无热告警 |
| GUN-003 | STA-02 | 正常 | 有热告警记录，无频繁插拔 |
| **GUN-004** | **STA-02** | **限用** | **24小时内同时有两类告警，已触发限用** |
| GUN-005 | STA-03 | 正常 | 正常使用历史数据 |

### 体验流程

1. 查看限用枪列表：`GET /api/guns/restricted` → 应返回 GUN-004
2. 向限用枪登记插拔：`POST /api/plug`（gun_id=GUN-004）→ 观察限用返回格式
3. 查看 GUN-004 状态：`GET /api/gun/GUN-004` → 查看详细状态
4. 解除 GUN-004 限用：`POST /api/gun/GUN-004/unrestrict`
5. 再次登记插拔：步骤 2 可正常登记
6. 体验告警触发：向 GUN-001 在 10 分钟内连续上报 4 次插拔，且其中一次温度 ≥52℃ → 观察触发限用

## 本地开发

### 安装依赖

```bash
pip install -r requirements.txt
```

### 初始化数据

```bash
python -m app.init_data
```

### 启动服务

```bash
uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

## 项目结构

```
.
├── app/
│   ├── __init__.py
│   ├── main.py          # API 路由主入口
│   ├── models.py        # SQLAlchemy 数据模型
│   ├── schemas.py       # Pydantic 数据模型
│   ├── crud.py          # 核心业务逻辑
│   ├── database.py      # 数据库连接配置
│   └── init_data.py     # 演示数据初始化
├── data/                # SQLite 数据文件（运行时创建）
├── Dockerfile
├── docker-compose.yml
├── requirements.txt
└── README.md
```

## 配置参数（可调整）

在 [crud.py](file:///e:/solo0607/project/ych-0529-1/app/crud.py#L8-L11) 中可调整：

```python
HEAT_ALERT_THRESHOLD = 52.0           # 热告警温度阈值
FREQUENT_PLUG_WINDOW_MINUTES = 10     # 频繁插拔时间窗口
FREQUENT_PLUG_THRESHOLD = 4           # 频繁插拔次数阈值
RESTRICTION_WINDOW_HOURS = 24         # 限用判断时间窗口
```
