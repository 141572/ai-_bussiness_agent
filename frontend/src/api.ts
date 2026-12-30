import type {
  AdminConversation,
  AdminConversationDetail,
  AdminProduct,
  AuditLog,
  ChatResponse,
  ConversationMessages,
  ConversationSummary,
  DemoAccount,
  DemoReceiver,
  Handoff,
  HandoffDetail,
  Health,
  LoginResponse,
  Message,
  Metrics,
  Order,
  Product,
  ToolExecution,
  User,
  WebhookDelivery,
  WebhookEndpoint,
} from "./types";

const API_BASE = "/api/v1";
const TOKEN_KEY = "aiab_token";
const USER_KEY = "aiab_user";

export class ApiError extends Error {
  status: number;
  code: string;
  requestId: string | null;
  constructor(status: number, code: string, message: string, requestId: string | null) {
    super(message);
    this.status = status;
    this.code = code;
    this.requestId = requestId;
  }
}

// ---- token storage ---------------------------------------------------------

export function getToken(): string | null {
  return localStorage.getItem(TOKEN_KEY);
}

export function getStoredUser(): User | null {
  const raw = localStorage.getItem(USER_KEY);
  if (!raw) return null;
  try {
    return JSON.parse(raw) as User;
  } catch {
    return null;
  }
}

export function storeSession(token: string, user: User): void {
  localStorage.setItem(TOKEN_KEY, token);
  localStorage.setItem(USER_KEY, JSON.stringify(user));
}

export function clearSession(): void {
  localStorage.removeItem(TOKEN_KEY);
  localStorage.removeItem(USER_KEY);
}

type UnauthorizedHandler = () => void;
let onUnauthorized: UnauthorizedHandler | null = null;
export function setUnauthorizedHandler(fn: UnauthorizedHandler | null): void {
  onUnauthorized = fn;
}

// ---- core request ----------------------------------------------------------

interface RequestOptions {
  method?: "GET" | "POST" | "PATCH" | "PUT" | "DELETE";
  body?: unknown;
  headers?: Record<string, string>;
  auth?: boolean;
}

function extractError(status: number, data: unknown): { code: string; message: string } {
  if (data && typeof data === "object" && "detail" in data) {
    const detail = (data as { detail: unknown }).detail;
    if (detail && typeof detail === "object" && !Array.isArray(detail)) {
      const d = detail as { code?: unknown; message?: unknown };
      return {
        code: typeof d.code === "string" ? d.code : `HTTP_${status}`,
        message: typeof d.message === "string" ? d.message : `Terjadi kesalahan (HTTP ${status}).`,
      };
    }
    if (typeof detail === "string") return { code: `HTTP_${status}`, message: detail };
    if (Array.isArray(detail)) {
      // FastAPI validation error
      return { code: "VALIDATION_ERROR", message: "Input tidak valid. Periksa kembali data yang dikirim." };
    }
  }
  if (status >= 500) return { code: `HTTP_${status}`, message: "Server sedang bermasalah. Coba lagi sebentar." };
  return { code: `HTTP_${status}`, message: `Terjadi kesalahan (HTTP ${status}).` };
}

export async function request<T>(path: string, opts: RequestOptions = {}): Promise<T> {
  const { method = "GET", body, headers = {}, auth = true } = opts;
  const h: Record<string, string> = { Accept: "application/json", ...headers };
  if (body !== undefined) h["Content-Type"] = "application/json";
  const token = getToken();
  if (auth && token) h["Authorization"] = `Bearer ${token}`;

  let res: Response;
  try {
    res = await fetch(path.startsWith("/health") ? path : `${API_BASE}${path}`, {
      method,
      headers: h,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch {
    throw new ApiError(0, "NETWORK_ERROR", "Tidak dapat terhubung ke server. Pastikan backend berjalan.", null);
  }

  const requestId = res.headers.get("X-Request-ID");
  let data: unknown = null;
  const text = await res.text();
  if (text) {
    try {
      data = JSON.parse(text);
    } catch {
      data = null;
    }
  }

  if (!res.ok) {
    const { code, message } = extractError(res.status, data);
    if (res.status === 401 && auth) {
      clearSession();
      onUnauthorized?.();
    }
    throw new ApiError(res.status, code, message, requestId);
  }
  return data as T;
}

export function errorMessage(err: unknown): string {
  if (err instanceof ApiError) return err.message;
  if (err instanceof Error) return err.message;
  return "Terjadi kesalahan yang tidak diketahui.";
}

// ---- endpoints -------------------------------------------------------------

export const api = {
  // auth
  login: (email: string, password: string) =>
    request<LoginResponse>("/auth/login", { method: "POST", body: { email, password }, auth: false }),
  me: () => request<User>("/auth/me"),
  demoAccounts: () => request<DemoAccount[]>("/auth/demo-accounts", { auth: false }),

  // chat
  sendMessage: (message: string, conversation_id?: string | null) =>
    request<ChatResponse>("/chat/messages", {
      method: "POST",
      body: conversation_id ? { conversation_id, message } : { message },
    }),
  confirm: (actionId: string, decision: "approve" | "reject") =>
    request<ChatResponse>(`/chat/confirmations/${encodeURIComponent(actionId)}`, {
      method: "POST",
      body: { decision },
    }),
  conversations: () => request<ConversationSummary[]>("/chat/conversations"),
  conversationMessages: (id: string) =>
    request<ConversationMessages>(`/chat/conversations/${encodeURIComponent(id)}/messages`),
  createHandoff: (conversation_id: string, reason: string, summary?: string) =>
    request<Handoff>("/handoffs", { method: "POST", body: { conversation_id, reason, summary } }),

  // business
  products: () => request<Product[]>("/products"),
  orders: () => request<Order[]>("/orders"),

  // admin
  metrics: () => request<Metrics>("/admin/metrics"),
  adminConversations: (status?: string) =>
    request<AdminConversation[]>(`/admin/conversations${status ? `?status=${encodeURIComponent(status)}` : ""}`),
  adminConversation: (id: string) =>
    request<AdminConversationDetail>(`/admin/conversations/${encodeURIComponent(id)}`),
  toolExecutions: (limit = 100) => request<ToolExecution[]>(`/admin/tool-executions?limit=${limit}`),
  auditLogs: (limit = 100) => request<AuditLog[]>(`/admin/audit-logs?limit=${limit}`),
  handoffs: (status?: string) =>
    request<HandoffDetail[]>(`/admin/handoffs${status ? `?status=${encodeURIComponent(status)}` : ""}`),
  assignHandoff: (id: string) =>
    request<HandoffDetail>(`/admin/handoffs/${encodeURIComponent(id)}/assign`, { method: "POST" }),
  addHandoffNote: (id: string, note: string) =>
    request<HandoffDetail>(`/admin/handoffs/${encodeURIComponent(id)}/notes`, { method: "POST", body: { note } }),
  replyHandoff: (id: string, message: string) =>
    request<Message>(`/admin/handoffs/${encodeURIComponent(id)}/reply`, { method: "POST", body: { message } }),
  resolveHandoff: (id: string) =>
    request<HandoffDetail>(`/admin/handoffs/${encodeURIComponent(id)}/resolve`, { method: "POST" }),
  webhookEndpoints: () => request<WebhookEndpoint[]>("/admin/webhooks/endpoints"),
  createWebhookEndpoint: (body: { url: string; description?: string; event_types: string[] }) =>
    request<WebhookEndpoint>("/admin/webhooks/endpoints", { method: "POST", body }),
  updateWebhookEndpoint: (id: string, body: { is_active?: boolean; url?: string; event_types?: string[] }) =>
    request<WebhookEndpoint>(`/admin/webhooks/endpoints/${encodeURIComponent(id)}`, { method: "PATCH", body }),
  webhookDeliveries: (limit = 100) => request<WebhookDelivery[]>(`/admin/webhooks/deliveries?limit=${limit}`),
  replayDelivery: (id: string) =>
    request<WebhookDelivery>(`/admin/webhooks/deliveries/${encodeURIComponent(id)}/replay`, { method: "POST" }),
  testWebhook: (endpoint_id: string) =>
    request<WebhookDelivery>("/webhooks/test", { method: "POST", body: { endpoint_id } }),
  demoReceiver: () => request<DemoReceiver>("/admin/webhooks/demo-receiver"),
  setDemoReceiver: (fail_mode: boolean) =>
    request<DemoReceiver>("/admin/webhooks/demo-receiver", { method: "POST", body: { fail_mode } }),
  adminProducts: () => request<AdminProduct[]>("/admin/products"),
  createProduct: (body: { sku: string; name: string; description?: string; price: number; stock_qty: number; is_active?: boolean }) =>
    request<AdminProduct>("/admin/products", { method: "POST", body }),
  updateProduct: (id: string, body: { price?: number; stock_qty?: number; is_active?: boolean }) =>
    request<AdminProduct>(`/admin/products/${encodeURIComponent(id)}`, { method: "PATCH", body }),

  health: () => request<Health>("/health", { auth: false }),
};
