# clawhunt-2172-me-resources-api

会员端「我的发布」接口服务：Python 3.11 + FastAPI + SQLAlchemy 2.0 + Alembic + PostgreSQL 16。
表结构只有一个来源：`alembic/versions/` 下的迁移链；仓库与应用启动、测试夹具都不调用 `Base.metadata.create_all`。
业务数据全部为虚构测试数据，接口遵循订单 S3-MINI-039 的范围。

## 功能范围

| 方法 | 路径 | 说明 |
| --- | --- | --- |
| GET | `/api/mini/me/resources/summary` | 返回各状态数量 `{draft, pending_review, published, rejected, offline, expired}` |
| GET | `/api/mini/me/resources?status=&cursor=` | cursor 分页列出本企业资源，仅返回 `connect_count` 汇总，不含任何意向发起人信息 |
| POST | `/api/mini/me/resources/{id}/offline` | 下架（`published` → `offline`，原因枚举：已完成对接 / 信息过期 / 其他） |
| POST | `/api/mini/me/resources/{id}/renew` | 续期 30/60/90 天（`published` 直接延长；`expired` 续期后回到 `pending_review`） |
| DELETE | `/api/mini/me/resources/{id}` | 只能删除 `draft`（软删除），其他状态返回 409 |

权限模型：企业管理员可操作本企业全部资源；普通成员只能操作自己创建的资源。
越权访问一律返回 **404**（不是 403），避免泄漏资源是否存在。

## 鉴权与身份（签名凭据，不信任明文身份头）

每个请求需要两个头：

- `X-Auth-Token`：服务级共享令牌，与 `APP_AUTH_TOKEN` 常量时间比较；它只证明调用方可以访问本服务。
- `X-User-Token`：网关注册/登录后签发的**签名身份凭据**，内容为 `uid|org_id|role|exp`，外层是
  `base64url(payload) + "." + base64url(HMAC-SHA256(key, payload))`，签名密钥由 `APP_AUTH_TOKEN` 派生
  （`HMAC-SHA256(APP_AUTH_TOKEN, "me-resources/identity/v1")`，见 `app/identity.py`）。

服务端对每个请求先验签、再校验过期（`exp` 为 Unix 秒，精确到秒），签名缺失、被篡改、由其它密钥签发或已过期
一律返回 **401** 且不产生任何业务副作用；明文 `X-User-Id` / `X-Org-Id` / `X-User-Role` 不再被读取，调用方无法自封管理员。

本地联调可用同一 `APP_AUTH_TOKEN` 签发身份：

```bash
APP_AUTH_TOKEN=<secret> python scripts/mint_identity.py --user-id user-1 --org-id org-alpha --role member
```

生产环境把 `app/identity.py` 的 `decode_identity()` 换成统一身份服务的 JWT 校验（同样校验签名与过期）即可，
`CurrentUser` 与权限判定无需改动；共享密钥的轮换与吊销不在本单范围。

## 数据库与迁移（PostgreSQL 16）

`resources` 表按核心团队的统一约定建表：`id`（字符串主键）、`org_id`（租户）、`site_id`（站点，可为空）、
`created_at` / `created_by` / `updated_at`（审计列）、`deleted_at`（软删除标记，非空即已删除，所有查询都会带上 `deleted_at IS NULL`）。
金额类字段不入库，本单只读 `view_count` / `connect_count` 两个整数计数。

`resources.status` 在迁移里是 `sa.Enum(native_enum=False, create_constraint=True)`：在 PostgreSQL 上渲染为
`VARCHAR(14)` + `CHECK (status IN (...))`，不占用 PostgreSQL 原生 ENUM 类型，允许值
`draft` / `pending_review` / `published` / `rejected` / `offline` / `expired`。

### 迁移命令

```bash
# 在仓库根目录执行；DATABASE_URL 指向目标库
alembic upgrade head          # 建表并写入版本号 0001
alembic current               # 查看当前版本
alembic downgrade base        # 回滚（删表）
alembic upgrade head --sql    # 只打印 DDL，不连库
```

迁移版本 `0001_create_me_resources` 建出 `resources` 与 `resource_intents` 两张表、三个索引与状态 CHECK 约束；
`alembic_version` 表由 Alembic 自行维护。

### 新增迁移的流程

1. 修改 `app/models.py` 后执行 `alembic revision -m "描述"` 生成 `alembic/versions/` 下的新文件；
2. 手写 `upgrade()` / `downgrade()`，`down_revision` 指向上一个 revision（当前是 `0001`）；
3. 本地对一个空库执行 `alembic upgrade head`，确认 `alembic current` 为新版本；
4. 再执行 `alembic downgrade -1` 与 `alembic upgrade head` 验证可回滚；
5. 提交迁移文件与代码改动，部署流水线先跑 `alembic upgrade head` 再启动服务。

### 启动时迁移

`app/main.py` 的 lifespan 会调用 `app/database.py` 的 `upgrade_schema()` 执行一次 `alembic upgrade head`，
与部署流水线的迁移结果幂等；表结构不会出现「代码里有、库里没有」的分叉。

## expired 状态约定

`expired` 最终由资源对接模块维护。当对接模块尚未回写状态时，本服务在**查询时**以 `expire_at < 当前时间` 判定为 `expired`
（仅对 `status=published` 且已过期的资源生效），summary 计数、列表过滤、续期分支都复用同一判定函数（见 `app/timeutils.py`）。

## 运行前提

- Python 3.11+
- PostgreSQL 16（用 `psycopg` 3 驱动）；不需要 Redis 或其它外部服务
- 一个可写的数据库（或已建好的 schema），用于 `alembic upgrade head` 与测试

## 配置（仅环境变量）

所有配置只从环境变量读取，仓库不包含任何口令字面量，也不提供默认口令回退。变量名见 `.env.example`：

- `APP_AUTH_TOKEN`（必填）：服务级共享令牌，同时用于派生 `X-User-Token` 的签名密钥。缺失时进程直接报错退出。
- `DATABASE_URL`（必填）：SQLAlchemy 连接串，指向 PostgreSQL 16，例如 `postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE`。
  若目标实例用独立 schema 隔离，可在连接串里带上 `options=-csearch_path%3DSCHEMA`，口令中的 `#` 等字符按 URL 规则编码。

```bash
cp .env.example .env      # Windows: Copy-Item .env.example .env
# 编辑 .env，填入你自己的令牌与连接串
```

## 安装与运行

```bash
python -m venv .venv
# Windows
.\\.venv\\Scripts\\python.exe -m pip install -r requirements.txt
# macOS / Linux
# source .venv/bin/activate && pip install -r requirements.txt
```

`requirements.txt` 已包含运行、迁移与测试所需的全部依赖（FastAPI、SQLAlchemy、Alembic、psycopg、pytest 等），一条命令装完。

建表并启动服务（需先设置环境变量）：

```bash
# Windows PowerShell
$env:APP_AUTH_TOKEN = "your-token"
$env:DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE"
.\\.venv\\Scripts\\python.exe -m alembic upgrade head
.\\.venv\\Scripts\\python.exe -m uvicorn app.main:app
```

## 运行测试

测试只接受 PostgreSQL 16：`DATABASE_URL` 缺失或不是 `postgresql+psycopg://` 时，`tests/conftest.py` 直接以非零退出码中止，
不会静默切到别的后端。测试会话开始时执行一次 `alembic upgrade head`，随后每个用例前 `TRUNCATE` 两张业务表。

```bash
# 指向一个可写的 PostgreSQL 16 库（测试会清空 resources / resource_intents）
$env:DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE"
$env:APP_AUTH_TOKEN = "your-token"
.\\.venv\\Scripts\\python.exe -m pytest -v
```

当前 38 个用例：summary 六状态计数与租户隔离、状态过滤、cursor 分页遍历与非法 cursor、下架与枚举校验、
两种续期分支、删除草稿与 409、成员/管理员越权语义、`created_by_me`、列表项字段白名单与隐私哨兵、
Alembic 建表与 CLI 幂等两条迁移用例，以及 11 条签名身份用例（合法通过、篡改 uid/角色、过期、缺凭据、
明文头被忽略、其它密钥签发、401 无副作用、过期边界、令牌格式）。

pytest 的会话头会打印实际后端与版本，例如：

```
database: sqlalchemy.dialects.postgresql.psycopg.PGDialect_psycopg (PostgresqlImpl); server_version=16.16; database=...; schema: alembic upgrade head
```

## 证据

| 文件 | 内容 |
| --- | --- |
| `docs/checks/pytest-postgres.log` | PostgreSQL 16.16 上 `python -m pytest -v` 的原始输出（38 passed，含 11 条签名身份用例），含 `PostgresqlImpl` 与 `server_version=16.16` 头行 |
| `docs/checks/alembic-upgrade.log` | 空 schema 执行 `alembic upgrade head` 的原始输出 + inspector 导出的表结构（3 表 / 16 列 / 3 索引 / 1 个状态 CHECK） |
| `docs/checks/ac-states.log` | 逐条 AC 的期望值与实测值、对应用例 |
| `docs/checks/clean-venv.log` | 全新 venv 仅按 `requirements.txt` 安装后跑完整套用例的记录（pip → 迁移 → pytest，三段 exit 0） |
| `docs/checks/backend-guard.log` | `DATABASE_URL=sqlite://` 与未设置 `DATABASE_URL` 两种情况的原始输出：均在收集用例前 exit 4，拒绝非 PostgreSQL 后端 |
| `docs/checks/identity-token.log` | 签名身份用例的原始输出：合法签名 200，篡改 uid/角色、过期、缺凭据、明文头、异密钥均 401，且 401 无业务副作用 |
| `docs/checks/pytest.log`、`docs/checks/pytest-pg16.log` | 历史文件名保留，内容为本次 PostgreSQL 16 全套用例原始输出的副本（与 `pytest-postgres.log` 同源） |
| `docs/checks/pip-install.log` | 全新 venv 中 `python -m pip install -r requirements.txt` 的原始输出 |
| `docs/checks/pg16-clean-venv.log` | 本次干净 venv 的 pip → 迁移 → 全套用例三段记录 |
| `requirements-pg.txt` | 说明文件：依赖统一走 `requirements.txt`（含 `psycopg`），PostgreSQL 16 由 `DATABASE_URL` 指定 |

### 复现证据

准备一个空的 PostgreSQL 16 库（或独立 schema），然后：

```bash
$env:DATABASE_URL = "postgresql+psycopg://USER:PASSWORD@HOST:PORT/DATABASE"
.\\.venv\\Scripts\\python.exe scripts\\pg16_verify.py
```

脚本会执行迁移、导出表结构、跑完整套用例，并把两份原始输出写回 `docs/checks/`；
写入前会把连接串与监听地址替换成不含凭据的示例串，因此日志可以直接提交。

## OpenAPI 片段

`docs/openapi.json` 为完整的 OpenAPI 3.1 文档，可用 `.\\.venv\\Scripts\\python.exe scripts/export_openapi.py` 重新生成。
核心片段另见 `docs/openapi-fragment.md`。

## 目录结构

```
app/
  config.py      环境变量配置（缺失即报错）
  database.py    SQLAlchemy 引擎/会话 + upgrade_schema()
  models.py      Resource / ResourceIntent 模型与状态枚举
  timeutils.py   expired 派生判定
  auth.py        共享令牌 + 签名身份的鉴权与租户/角色上下文
  identity.py    X-User-Token 的签发/验签与过期校验
  schemas.py     Pydantic 响应模型
  service.py     业务逻辑与权限判定
  api.py         路由
  main.py        应用入口（启动时执行迁移）
alembic/
  env.py         绑定 target_metadata，URL 取自环境变量
  versions/0001_create_me_resources.py  建表/索引/状态 CHECK
tests/           pytest 用例（覆盖 AC1/AC2/AC3 与迁移链）
docs/            OpenAPI 片段与 checks 证据
scripts/         身份令牌签发、OpenAPI 导出、PostgreSQL 16 证据重跑
```

## 与其它工单的对接点

- 认证：真实环境由统一身份服务签发 JWT；把 `app/identity.py` 的 `decode_identity()` 换成其验签实现即可，
  当前实现已做 HMAC 验签与过期校验，不接受任何明文身份头。
- `expired` 状态：若资源对接模块后续回写 `status`，删除 `app/timeutils.py` 的派生逻辑即可无缝切换。
- `connect_count`：真实计数由资源对接模块统计后落到 `resources.connect_count`；本服务只读该汇总值。
- 迁移：后续工单追加 `alembic/versions/0002_*.py`，`down_revision` 指向 `0001`，即可并入同一条迁移链。