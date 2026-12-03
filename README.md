# clawhunt-2172-me-resources-api

会员端「我的发布」接口服务：FastAPI + SQLAlchemy 2.0，主路径使用 SQLite 内存库离线运行。

本仓库是一个可独立运行的演示实现，业务表与接口遵循订单 S3-MINI-039 的范围，数据全部为虚构测试数据。

## 功能范围

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/mini/me/resources/summary` | 返回各状态数量 `{draft, pending_review, published, rejected, offline, expired}` |
| GET | `/api/mini/me/resources?status=&cursor=` | cursor 分页列出本企业资源，仅返回 `connect_count` 汇总，不含任何意向发起人信息 |
| POST | `/api/mini/me/resources/{id}/offline` | 下架（`published` → `offline`，原因枚举：已完成对接 / 信息过期 / 其他） |
| POST | `/api/mini/me/resources/{id}/renew` | 续期 30/60/90 天（`published` 直接延长；`expired` 续期后回到 `pending_review`） |
| DELETE | `/api/mini/me/resources/{id}` | 只能删除 `draft`（软删除），其他状态返回 409 |

权限模型：企业管理员（`X-User-Role: admin`）可操作本企业全部资源；普通成员只能操作自己创建的资源。越权访问一律返回 **404**（不是 403），避免泄漏资源是否存在。

## expired 状态约定

`expired` 最终由资源对接模块维护。当对接模块尚未回写状态时，本服务在**查询时**以 `expire_at < 当前时间` 判定为 `expired`（仅对 `status=published` 且已过期的资源生效），summary 计数、列表过滤、续期分支都复用同一判定函数（见 `app/timeutils.py`）。

## 运行前提

- Python 3.11+
- 无外部服务依赖；默认使用 SQLite 内存库

## 配置（仅环境变量）

所有配置只从环境变量读取，仓库不包含任何口令字面量。变量名示例见 `.env.example`：

- `APP_AUTH_TOKEN`（必填）：接口鉴权令牌。缺失时进程直接报错退出，不提供任何默认回退值。
- `DATABASE_URL`（可选）：SQLAlchemy 数据库连接串，默认 `sqlite://`（内存库）。

```bash
cp .env.example .env      # Windows: Copy-Item .env.example .env
# 编辑 .env，为 APP_AUTH_TOKEN 填入你自己的随机令牌
```

> 实际运行前必须把 `.env` 中的 `APP_AUTH_TOKEN` 设为非空；程序启动时读取该变量，未设置则抛错退出。

## 安装与运行

```bash
python -m venv .venv
# Windows
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# macOS / Linux
# source .venv/bin/activate && pip install -r requirements.txt
```

启动服务（需先设置 `APP_AUTH_TOKEN`）：

```bash
# Windows PowerShell
$env:APP_AUTH_TOKEN = "your-token"; .\.venv\Scripts\python.exe -m uvicorn app.main:app
```

## 运行测试

```bash
.\.venv\Scripts\python.exe -m pytest -v
```

预期输出：`24 passed`（详见 `docs/checks/pytest.log`）。

## OpenAPI 片段

`docs/openapi.json` 为完整的 OpenAPI 3.1 文档，可用 `.\.venv\Scripts\python.exe scripts\export_openapi.py` 重新生成。核心片段另见 `docs/openapi-fragment.md`。

## 目录结构

```
app/
  config.py      环境变量配置（令牌缺失即报错）
  database.py    SQLAlchemy 引擎/会话
  models.py      Resource / ResourceIntent 模型
  timeutils.py   expired 派生判定
  auth.py        鉴权与租户/角色上下文
  schemas.py     Pydantic 响应模型
  service.py     业务逻辑与权限判定
  api.py         路由
  main.py        应用入口
tests/           pytest 用例（覆盖 AC1/AC2/AC3）
docs/            OpenAPI 片段与 checks 证据
```

## 与其它工单的对接点

- 认证：真实环境应由统一身份服务提供调用者 `user_id / org_id / role`；此处为离线运行以请求头注入，属接口桩。
- `expired` 状态：若资源对接模块后续回写 `status`，删除 `app/timeutils.py` 的派生逻辑即可无缝切换。
- `connect_count`：真实计数由资源对接模块统计后落到 `resources.connect_count`；本服务只读该汇总值。