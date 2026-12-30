export type Role = "customer" | "operator" | "admin";

export interface User {
  id: string;
  email: string;
  role: Role;
  display_name: string;
  customer_id: string | null;
}

export interface LoginResponse {
  access_token: string;
  token_type: "bearer";
  user: User;
}

export interface DemoAccount {
  email: string;
  password: string;
  role: Role;
  label: string;
}

export type MessageRole = "user" | "assistant" | "operator" | "system";

export interface Message {
  id: string;
  role: MessageRole;
  content: string;
  created_at: string;
}

export type ToolStatus = "success" | "error" | "denied" | "timeout" | "invalid";

export interface ToolEvent {
  tool_name: string;
  label: string;
  status: ToolStatus;
  duration_ms: number;
  error_code: string | null;
}

export interface PendingActionItem {
  sku: string;
  name: string;
  quantity: number;
  unit_price: number;
  subtotal: number;
}

export interface PendingAction {
  id: string;
  action_type: "create_order";
  status: "pending" | "approved" | "rejected" | "expired";
  summary: {
    items: PendingActionItem[];
    address: string;
    total_amount: number;
    currency: "IDR";
  };
  expires_at: string;
}

export interface Handoff {
  ticket_id: string;
  status: "open" | "assigned" | "resolved";
  reason: string;
  summary: string;
  created_at: string;
}

export type ConversationStatus = "active" | "handed_off" | "closed";

export interface ChatResponse {
  conversation_id: string;
  conversation_status: ConversationStatus;
  reply: Message;
  tool_events: ToolEvent[];
  pending_action: PendingAction | null;
  handoff: Handoff | null;
  request_id: string;
}

export interface ConversationSummary {
  id: string;
  status: ConversationStatus;
  created_at: string;
  updated_at: string;
  last_message: string | null;
}

export interface ConversationMessages {
  conversation_id: string;
  status: ConversationStatus;
  messages: Message[];
  pending_action: PendingAction | null;
  handoff: Handoff | null;
}

export interface Product {
  id: string;
  sku: string;
  name: string;
  price: number;
  stock_qty: number;
}

export interface AdminProduct extends Product {
  is_active: boolean;
}

/** Order shape is not fully specified in the contract; render defensively. */
export interface Order {
  id: string;
  status?: string;
  total_amount?: number;
  created_at?: string;
  items?: { sku?: string; name?: string; quantity?: number }[];
  [key: string]: unknown;
}

export interface ToolByName {
  tool_name: string;
  total: number;
  success: number;
  error: number;
  avg_ms: number;
  p95_ms: number;
}

export interface Metrics {
  conversations_total: number;
  conversations_active: number;
  conversations_handed_off: number;
  messages_total: number;
  tool_calls_total: number;
  tool_calls_success: number;
  tool_calls_error: number;
  tool_success_rate: number;
  tool_by_name: ToolByName[];
  handoffs_total: number;
  handoffs_open: number;
  handoff_rate: number;
  response_latency_p50_ms: number;
  response_latency_p95_ms: number;
  orders_created_via_agent: number;
  confirmation_compliance: number | null;
  webhook: {
    total: number;
    success: number;
    pending: number;
    retrying: number;
    dead: number;
    success_rate: number | null;
  };
}

export interface AdminConversation {
  id: string;
  customer_id: string | null;
  customer_name: string | null;
  status: ConversationStatus;
  channel: string;
  message_count: number;
  created_at: string;
  updated_at: string;
}

export interface ToolExecution {
  id: string;
  conversation_id: string | null;
  tool_name: string;
  status: string;
  duration_ms: number;
  error_code: string | null;
  input_redacted: unknown;
  created_at: string;
}

export interface AdminConversationDetail {
  conversation: AdminConversation;
  messages: Message[];
  tool_executions: ToolExecution[];
  handoffs: Handoff[];
}

export interface AuditLog {
  id: string;
  actor: string;
  action: string;
  resource_id: string | null;
  outcome: string;
  timestamp: string;
  metadata_redacted: unknown;
}

export interface HandoffNote {
  author: string;
  note: string;
  created_at: string;
}

export interface HandoffDetail extends Handoff {
  id: string;
  conversation_id: string;
  customer_name: string | null;
  assigned_to: string | null;
  notes: HandoffNote[];
}

export interface WebhookEndpoint {
  id: string;
  url: string;
  description: string | null;
  event_types: string[];
  is_active: boolean;
  created_at: string;
}

export interface WebhookDelivery {
  id: string;
  event_id: string;
  event_type: string;
  endpoint_id: string;
  endpoint_url: string;
  status: "pending" | "success" | "retrying" | "dead";
  attempts: number;
  last_status_code: number | null;
  last_error: string | null;
  last_attempt_at: string | null;
  next_attempt_at: string | null;
  created_at: string;
}

export interface DemoReceiver {
  fail_mode: boolean;
  received: {
    event_id: string;
    event_type: string;
    signature_valid: boolean;
    received_at: string;
    payload: unknown;
  }[];
}

export interface Health {
  status: "ok" | "degraded";
  database: "ok" | "error";
  llm_provider: string;
  version: string;
}
