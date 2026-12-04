# OpenAPI 片段（我的发布接口）

以下为与本单 5 个接口相关的最小 OpenAPI 3.1 片段；完整文档见同目录 `openapi.json`。

```yaml
openapi: 3.1.0
info:
  title: Member Mini-program Me-Resources API
  version: 1.1.0
paths:
  /api/mini/me/resources/summary:
    get:
      tags: [me-resources]
      summary: 各状态数量统计
      parameters:
        - { name: X-Auth-Token, in: header, required: true, schema: { type: string } }
        - { name: X-User-Id, in: header, required: true, schema: { type: string } }
        - { name: X-Org-Id, in: header, required: true, schema: { type: string } }
        - { name: X-User-Role, in: header, required: false, schema: { type: string, enum: [member, admin] } }
      responses:
        '200':
          description: 各状态数量
          content:
            application/json:
              schema: { $ref: '#/components/schemas/StatusSummary' }
  /api/mini/me/resources:
    get:
      tags: [me-resources]
      summary: 分页列出本企业资源
      parameters:
        - { name: status, in: query, required: false, schema: { type: string, enum: [draft, pending_review, published, rejected, offline, expired] } }
        - { name: cursor, in: query, required: false, schema: { type: string } }
        - { name: limit, in: query, required: false, schema: { type: integer, minimum: 1, maximum: 100, default: 20 } }
        - { name: X-Auth-Token, in: header, required: true, schema: { type: string } }
        - { name: X-User-Id, in: header, required: true, schema: { type: string } }
        - { name: X-Org-Id, in: header, required: true, schema: { type: string } }
      responses:
        '200':
          description: 分页结果
          content:
            application/json:
              schema: { $ref: '#/components/schemas/ResourcePage' }
  /api/mini/me/resources/{resource_id}/offline:
    post:
      tags: [me-resources]
      summary: 下架资源
      parameters:
        - { name: resource_id, in: path, required: true, schema: { type: string } }
      requestBody:
        required: true
        content:
          application/json:
            schema: { $ref: '#/components/schemas/OfflineRequest' }
      responses:
        '200':
          description: 下架成功
          content:
            application/json:
              schema: { $ref: '#/components/schemas/ResourceListItem' }
        '404': { description: 资源不存在或越权 }
        '409': { description: 状态不允许下架 }
  /api/mini/me/resources/{resource_id}/renew:
    post:
      tags: [me-resources]
      summary: 续期资源
      parameters:
        - { name: resource_id, in: path, required: true, schema: { type: string } }
      requestBody:
        required: true
        content:
          application/json:
            schema: { $ref: '#/components/schemas/RenewRequest' }
      responses:
        '200':
          description: 续期成功
          content:
            application/json:
              schema: { $ref: '#/components/schemas/ResourceListItem' }
        '404': { description: 资源不存在或越权 }
        '409': { description: 状态不允许续期 }
  /api/mini/me/resources/{resource_id}:
    delete:
      tags: [me-resources]
      summary: 删除草稿（软删除）
      parameters:
        - { name: resource_id, in: path, required: true, schema: { type: string } }
      responses:
        '204': { description: 删除成功 }
        '404': { description: 资源不存在或越权 }
        '409': { description: 非草稿状态不允许删除 }
components:
  schemas:
    ResourceListItem:
      type: object
      description: 列表项，仅含 connect_count 汇总，绝不含意向发起人信息
      required: [id, title, type, category, status, reject_reason, view_count, connect_count, published_at, expire_at, updated_at, created_by_me]
      properties:
        id: { type: string }
        title: { type: string }
        type: { type: string }
        category: { type: string }
        status: { type: string }
        reject_reason: { type: [string, 'null'] }
        view_count: { type: integer }
        connect_count: { type: integer }
        published_at: { type: [string, 'null'], format: date-time }
        expire_at: { type: [string, 'null'], format: date-time }
        updated_at: { type: string, format: date-time }
        created_by_me: { type: boolean }
    ResourcePage:
      type: object
      required: [items, next_cursor, has_more]
      properties:
        items:
          type: array
          items: { $ref: '#/components/schemas/ResourceListItem' }
        next_cursor: { type: [string, 'null'] }
        has_more: { type: boolean }
    StatusSummary:
      type: object
      required: [draft, pending_review, published, rejected, offline, expired]
      properties:
        draft: { type: integer }
        pending_review: { type: integer }
        published: { type: integer }
        rejected: { type: integer }
        offline: { type: integer }
        expired: { type: integer }
    OfflineRequest:
      type: object
      required: [reason]
      properties:
        reason: { type: string, enum: [已完成对接, 信息过期, 其他] }
    RenewRequest:
      type: object
      required: [days]
      properties:
        days: { type: integer, enum: [30, 60, 90] }
```