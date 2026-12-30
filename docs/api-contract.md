# API Contract — AI Agent Business Automation (v1)

Base URL: `/api/v1` (backend FastAPI on `http://localhost:8000`). All responses are JSON.
Auth: `Authorization: Bearer <access_token>` (JWT). Roles: `customer`, `operator`, `admin`.
Errors: `{"detail": {"code": "STRING_CODE", "message": "Pesan manusiawi (ID)"}}` with proper HTTP status.
Every response carries header `X-Request-ID`.

## Auth
| Method | Path | Body | Response |
|---|---|---|---|
| POST | `/auth/login` | `{email, password}` | `{access_token, token_type:"bearer", user: User}` |
| GET | `/auth/me` | – | `User` |
| GET | `/auth/demo-accounts` | – (public, only when DEMO_MODE) | `[{email, password, role, label}]` |

`User = {id, email, role, display_name, customer_id: string|null}`

## Chat (customer)
| Method | Path | Body | Response |
|---|---|---|---|
| POST | `/chat/messages` | `{conversation_id?: string, message: string}` | `ChatResponse` |
| POST | `/chat/confirmations/{action_id}` | `{decision: "approve"|"reject"}` | `ChatResponse` |
| GET | `/chat/conversations` | – | `[{id, status, created_at, updated_at, last_message: string|null}]` |
| GET | `/chat/conversations/{id}/messages` | – | `{conversation_id, status, messages: Message[], pending_action: PendingAction|null, handoff: Handoff|null}` |
| POST | `/handoffs` | `{conversation_id, reason, summary?}` | `Handoff` (the "Hubungi customer service" button) |

```ts
ChatResponse = {
  conversation_id: string,
  conversation_status: "active" | "handed_off" | "closed",
  reply: Message,
  tool_events: ToolEvent[],
  pending_action: PendingAction | null,   // show confirmation card with Setuju / Batal buttons
  handoff: Handoff | null,
  request_id: string
}
Message = { id: string, role: "user"|"assistant"|"operator"|"system", content: string, created_at: string }
ToolEvent = { tool_name: string, label: string /* e.g. "Memeriksa pesanan…" */, status: "success"|"error"|"denied"|"timeout"|"invalid", duration_ms: number, error_code: string|null }
PendingAction = {
  id: string, action_type: "create_order", status: "pending"|"approved"|"rejected"|"expired",
  summary: { items: {sku, name, quantity, unit_price, subtotal}[], address: string, total_amount: number, currency: "IDR" },
  expires_at: string
}
Handoff = { ticket_id: string, status: "open"|"assigned"|"resolved", reason: string, summary: string, created_at: string }
```
When `conversation_status == "handed_off"`, the UI should poll `GET /chat/conversations/{id}/messages` every ~4s to show operator replies (role `operator`).

## Business resources
| Method | Path | Notes |
|---|---|---|
| GET | `/products` | active catalog `[{id, sku, name, price, stock_qty}]` |
| GET | `/customers/{id}` | masked profile; customer may only read own |
| GET | `/orders` | own orders (admin: all) |
| GET | `/orders/{id}` | ownership validated |
| POST | `/orders` | header `Idempotency-Key` required; body `{items:[{sku, quantity}], address, confirmed: true}` |

## Admin / operator (role `admin`; handoff routes also allow `operator`)
| Method | Path | Body / Response |
|---|---|---|
| GET | `/admin/metrics` | `Metrics` (below) |
| GET | `/admin/conversations?status=` | `[{id, customer_id, customer_name, status, channel, message_count, created_at, updated_at}]` |
| GET | `/admin/conversations/{id}` | `{conversation, messages: Message[], tool_executions: ToolExecution[], handoffs: Handoff[]}` |
| GET | `/admin/tool-executions?limit=100` | `ToolExecution[]` = `{id, conversation_id, tool_name, status, duration_ms, error_code, input_redacted, created_at}` |
| GET | `/admin/audit-logs?limit=100` | `[{id, actor, action, resource_id, outcome, timestamp, metadata_redacted}]` |
| GET | `/admin/handoffs?status=` | `HandoffDetail[]` = Handoff + `{id, conversation_id, customer_name, assigned_to, notes: [{author, note, created_at}]}` |
| POST | `/admin/handoffs/{id}/assign` | – → HandoffDetail (take over) |
| POST | `/admin/handoffs/{id}/notes` | `{note}` → HandoffDetail |
| POST | `/admin/handoffs/{id}/reply` | `{message}` → Message (sent to customer as role `operator`) |
| POST | `/admin/handoffs/{id}/resolve` | – → HandoffDetail (conversation returns to AI) |
| GET | `/admin/webhooks/endpoints` | `[{id, url, description, event_types: string[], is_active, created_at}]` |
| POST | `/admin/webhooks/endpoints` | `{url, description?, event_types: string[]}` |
| PATCH | `/admin/webhooks/endpoints/{id}` | `{is_active?, url?, event_types?}` |
| GET | `/admin/webhooks/deliveries?limit=100` | `[{id, event_id, event_type, endpoint_id, endpoint_url, status: "pending"|"success"|"retrying"|"dead", attempts, last_status_code, last_error, last_attempt_at, next_attempt_at, created_at}]` |
| POST | `/admin/webhooks/deliveries/{id}/replay` | → delivery |
| POST | `/webhooks/test` | `{endpoint_id}` → delivery (sends `webhook.test` event) |
| GET | `/admin/webhooks/demo-receiver` | `{fail_mode: boolean, received: [{event_id, event_type, signature_valid, received_at, payload}]}` |
| POST | `/admin/webhooks/demo-receiver` | `{fail_mode: boolean}` (simulate endpoint failure for retry demo) |
| GET | `/admin/products` | all products incl. inactive `[{id, sku, name, price, stock_qty, is_active}]` |
| PATCH | `/admin/products/{id}` | `{price?, stock_qty?, is_active?}` |

```ts
Metrics = {
  conversations_total, conversations_active, conversations_handed_off, messages_total,
  tool_calls_total, tool_calls_success, tool_calls_error, tool_success_rate /*0..1*/,
  tool_by_name: {tool_name, total, success, error, avg_ms, p95_ms}[],
  handoffs_total, handoffs_open, handoff_rate /*0..1*/,
  response_latency_p50_ms, response_latency_p95_ms,
  orders_created_via_agent, confirmation_compliance /*0..1 or null*/,
  webhook: {total, success, pending, retrying, dead, success_rate /*0..1 or null*/}
}
```

## Health
`GET /health` → `{status: "ok"|"degraded", database: "ok"|"error", llm_provider: string, version: string}`
