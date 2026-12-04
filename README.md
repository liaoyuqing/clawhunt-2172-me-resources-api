# clawhunt-2172-me-resources-api

会员端「我的发布」接口服务：FastAPI + SQLAlchemy 2.0 + Alembic，主路径为 **PostgreSQL 16**，表结构只由迁移链建出。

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

## 数据库与迁移（主路径 PostgreSQL 16）

表结构只有一个来源：`alembic/versions/` 下的迁移脚本。应用启动与测试夹具都调用 `app/database.py` 的 `upgrade_schema()` 执行 `alembic upgrade head`，仓库内没有任何 `Base.metadata.create_all` 调用。

### 统一字段与软删除

`resources` 表按核心团队的统一约定建表：`id`（字符串主键）、`org_id`（租户）、`site_id`（站点，可为空）、`created_at` / `created_by` / `updated_at`（审计）、`deleted_at`（软删除标记，非空即已删除，所有查询都会带上 `deleted_at IS NULL`）。

### 状态枚举

`resources.status` 在迁移里是 `sa.Enum(native_enum=False, create_constraint=True)`：在 PostgreSQL 与 SQLite 上都渲染为 `VARCHAR(14)` + `CHECK (status IN (...))`，两边允许的取值完全一致，也不依赖 PostgreSQL 原生 ENUM 类型，便于后续跨库合并。当前值集为 `draft` / `pending_review` / `published` / `rejected` / `offline` / `expired`。

### 迁移命令

```bash
# 在仓库根目录执行；DATABASE_URL 指向目标库
alembic upgrade head          # 建表并写入版本号 0001
alembic current               # 查看当前版本
alembic downgrade base        # 回滚（删表）
alembic upgrade head --sql    # 只打印 DDL，不连库
```

迁移版本 `0001_create_me_resources` 建出 `resources` 与 `resource_intents` 两张表、三个索引与状态 CHECK 约束；`alembic_version` 表由 Alembic 自行维护。

## expired 状态约定

`expired` 最终由资源对接模块维护。当对接模块尚未回写状态时，本服务在**查询时**以 `expire_at < 当前时间` 判定为 `expired`（仅对 `status=published` 且已过期的资源生效），summary 计数、列表过滤、续期分支都复用同一判定函数（见 `app/timeutils.py`）。

## 运行前提

- Python 3.11+
- 主路径：PostgreSQL 16（`psycopg` 3 驱动）；无需 Redis 或其它外部服务
- 可选：SQLite 内存库，用于离线快速自测，不依赖任何数据库进程

## 配置（仅环境变量）

所有配置只从环境变量读取，仓库不包含任何口令字面量，也不提供默认口令回退。变量名示例见 `.env.example`：

- `APP_AUTH_TOKEN`（必填）：接口鉴权令牌。缺失时进程直接报错退出。
- `DATABASE_URL`（必填）：SQLAlchemy 连接串。主路径形如 `postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE`；离线快跑可用 `sqlite://`。
- `PGSERVER_DATA_DIR`（可选）：仅 `scripts/pg16_verify.py` 使用，指定内嵌 PostgreSQL 16 的数据目录。

```bash
cp .env.example .env      # Windows: Copy-Item .env.example .env
# 编辑 .env，填入你自己的令牌与连接串
```

## 安装与运行

```bash
python -m venv .venv
# Windows
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# macOS / Linux
# source .venv/bin/activate && pip install -r requirements.txt
```

`requirements.txt` 已包含运行、迁移与 SQLite 测试路径所需的全部依赖（FastAPI、SQLAlchemy、Alembic、psycopg、pytest 等），一条命令装完。

如果要复现内嵌 PostgreSQL 16 的证据脚本 `scripts/pg16_verify.py`，再装一份可选的 `requirements-pg.txt`（它通过 `-r requirements.txt` 引入上面全部依赖，只额外增加 `pgserver`，文件内容为纯 ASCII）：

```bash
.\\.venv\\Scripts\\python.exe -m pip install -r requirements-pg.txt
```

建表并启动服务（需先设置环境变量）：

```bash
# Windows PowerShell
$env:APP_AUTH_TOKEN = "your-token"
$env:DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE"
.\.venv\Scripts\python.exe -m alembic upgrade head
.\.venv\Scripts\python.exe -m uvicorn app.main:app
```

应用启动时也会执行一次 `upgrade_schema()`，因此离线 SQLite 路径无需额外建表步骤；生产环境建议仍由部署流水线先跑 `alembic upgrade head`。

## 运行测试

主路径（PostgreSQL 16）：

```bash
# 指向任意可写的 PG16 库；测试会先跑迁移链，再在每个用例前清空两张业务表
$env:DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE"
.\.venv\Scripts\python.exe -m pytest -v
```

可选离线快跑（SQLite 内存库，同一个迁移链）：

```bash
$env:APP_AUTH_TOKEN = "your-token"
$env:DATABASE_URL = "sqlite://"
.\.venv\Scripts\python.exe -m pytest -v
```

两条路径的用例完全相同，区别只在后端：PostgreSQL 16 用来证明真实数据库语义（`CHECK` 约束、`TRUNCATE`、时间比较），SQLite 内存库用于无数据库进程时的快速回归。当前共 27 个用例。

## 证据

| 文件 | 内容 |
| --- | --- |
| `docs/checks/alembic-upgrade.log` | 空库执行 `alembic upgrade head` 的原始输出 + inspector 导出的表结构 |
| `docs/checks/pytest-pg16.log` | PostgreSQL 16.2 上跑完整套用例的原始输出（含 `PostgresqlImpl` 与 `server_version` 行） |
| `docs/checks/pytest.log` | SQLite 内存库上的同一套用例输出，用于离线回归 |
| `docs/checks/ac-states.log` | 逐条 AC 的期望值与实测值 |

复现 PostgreSQL 证据（内嵌 PostgreSQL 16，无需外部服务）：

```bash
# 首次复现前多装一次可选的内嵌 PG 依赖
.\\.venv\\Scripts\\python.exe -m pip install -r requirements-pg.txt
$env:PGSERVER_DATA_DIR = "<可写的空目录或已有集群>"
.\.venv\Scripts\python.exe scripts\pg16_verify.py
```

脚本会重建 `clawhunt_2172` 库、执行迁移、导出表结构，再以该库为 `DATABASE_URL` 跑完整套用例，并把两份原始输出写回 `docs/checks/`。

## OpenAPI 片段

`docs/openapi.json` 为完整的 OpenAPI 3.1 文档，可用 `.\.venv\Scripts\python.exe scripts\export_openapi.py` 重新生成。核心片段另见 `docs/openapi-fragment.md`。

## 目录结构

```
app/
  config.py      环境变量配置（缺失即报错）
  database.py    SQLAlchemy 引擎/会话 + upgrade_schema()
  models.py      Resource / ResourceIntent 模型与状态枚举
  timeutils.py   expired 派生判定
  auth.py        鉴权与租户/角色上下文
  schemas.py     Pydantic 响应模型
  service.py     业务逻辑与权限判定
  api.py         路由
  main.py        应用入口（启动时执行迁移）
alembic/
  env.py         绑定 target_metadata，URL 取自环境变量
  versions/0001_create_me_resources.py  建表/索引/状态 CHECK
tests/           pytest 用例（覆盖 AC1/AC2/AC3 与迁移链）
docs/            OpenAPI 片段与 checks 证据
scripts/         OpenAPI 导出、PostgreSQL 16 证据复现
```

## 与其它工单的对接点

- 认证：真实环境应由统一身份服务提供调用者 `user_id / org_id / role`；此处为离线运行以请求头注入，属接口桩。
- `expired` 状态：若资源对接模块后续回写 `status`，删除 `app/timeutils.py` 的派生逻辑即可无缝切换。
- `connect_count`：真实计数由资源对接模块统计后落到 `resources.connect_count`；本服务只读该汇总值。
- 迁移：后续工单追加 `alembic/versions/0002_*.py` 即可并入同一条迁移链，`down_revision` 指向 `0001`。
