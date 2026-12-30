import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from "react";
import { api, errorMessage } from "../api";
import TopBar from "../components/TopBar";
import ConfirmationCard from "../components/ConfirmationCard";
import { MessageBubble, TypingIndicator } from "../components/ChatParts";
import { useInterval } from "../hooks";
import { formatDateTime, formatIDR, formatNumber } from "../format";
import type {
  ChatResponse,
  ConversationStatus,
  ConversationSummary,
  Handoff,
  Message,
  Order,
  PendingAction,
  Product,
  ToolEvent,
} from "../types";

const SUGGESTIONS = ["Cek pesanan ORD-10025", "Saya mau pesan produk", "Lihat profil saya", "Saya mau refund"];
const HANDOFF_REASON = "Permintaan pelanggan via tombol";
const HANDOFF_MESSAGE = "Saya ingin berbicara dengan customer service";

const STATUS_LABEL: Record<ConversationStatus, string> = {
  active: "Aktif",
  handed_off: "Dialihkan ke CS",
  closed: "Selesai",
};

export default function ChatPage() {
  const [conversations, setConversations] = useState<ConversationSummary[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [messages, setMessages] = useState<Message[]>([]);
  const [toolEvents, setToolEvents] = useState<Record<string, ToolEvent[]>>({});
  const [pendingAction, setPendingAction] = useState<PendingAction | null>(null);
  const [handoff, setHandoff] = useState<Handoff | null>(null);
  const [status, setStatus] = useState<ConversationStatus>("active");
  const [input, setInput] = useState("");
  const [sending, setSending] = useState(false);
  const [confirming, setConfirming] = useState(false);
  const [loadingConv, setLoadingConv] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [panelTab, setPanelTab] = useState<"orders" | "products">("orders");
  const [orders, setOrders] = useState<Order[] | null>(null);
  const [products, setProducts] = useState<Product[] | null>(null);
  const [panelError, setPanelError] = useState<string | null>(null);

  const listRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const activeRef = useRef<string | null>(null);
  activeRef.current = activeId;

  const loadConversations = useCallback(async () => {
    try {
      setConversations(await api.conversations());
    } catch (e) {
      setError(errorMessage(e));
    }
  }, []);

  const loadOrders = useCallback(async () => {
    try {
      setOrders(await api.orders());
    } catch (e) {
      setPanelError(errorMessage(e));
    }
  }, []);

  useEffect(() => {
    void loadConversations();
    void loadOrders();
    api
      .products()
      .then(setProducts)
      .catch((e) => setPanelError(errorMessage(e)));
  }, [loadConversations, loadOrders]);

  // auto-scroll on new content
  useEffect(() => {
    const el = listRef.current;
    if (el) el.scrollTop = el.scrollHeight;
  }, [messages, sending, pendingAction]);

  const loadMessages = useCallback(async (id: string, silent = false) => {
    if (!silent) setLoadingConv(true);
    try {
      const data = await api.conversationMessages(id);
      if (activeRef.current !== id) return;
      setMessages(data.messages);
      setStatus(data.status);
      setHandoff(data.handoff);
      setPendingAction(data.pending_action);
    } catch (e) {
      if (!silent) setError(errorMessage(e));
    } finally {
      if (!silent) setLoadingConv(false);
    }
  }, []);

  function selectConversation(id: string) {
    if (id === activeId) return;
    setActiveId(id);
    activeRef.current = id;
    setMessages([]);
    setPendingAction(null);
    setHandoff(null);
    setError(null);
    setSidebarOpen(false);
    void loadMessages(id);
  }

  function newConversation() {
    setActiveId(null);
    activeRef.current = null;
    setMessages([]);
    setPendingAction(null);
    setHandoff(null);
    setStatus("active");
    setError(null);
    setSidebarOpen(false);
    inputRef.current?.focus();
  }

  function applyResponse(res: ChatResponse) {
    setActiveId(res.conversation_id);
    activeRef.current = res.conversation_id;
    setStatus(res.conversation_status);
    setMessages((prev) => (prev.some((m) => m.id === res.reply.id) ? prev : [...prev, res.reply]));
    if (res.tool_events?.length) {
      setToolEvents((prev) => ({ ...prev, [res.reply.id]: res.tool_events }));
    }
    setPendingAction(res.pending_action);
    if (res.handoff) setHandoff(res.handoff);
    if (res.tool_events?.some((t) => t.tool_name.includes("order") && t.status === "success")) void loadOrders();
  }

  async function send(text: string) {
    const message = text.trim();
    if (!message || sending) return;
    setError(null);
    setInput("");
    const tempId = `tmp-${Date.now()}`;
    const optimistic: Message = { id: tempId, role: "user", content: message, created_at: new Date().toISOString() };
    setMessages((prev) => [...prev, optimistic]);
    setSending(true);
    try {
      const res = await api.sendMessage(message, activeId);
      applyResponse(res);
      void loadConversations();
    } catch (e) {
      setError(errorMessage(e));
      setMessages((prev) => prev.filter((m) => m.id !== tempId));
      setInput(message);
    } finally {
      setSending(false);
    }
  }

  async function decide(decision: "approve" | "reject") {
    if (!pendingAction || confirming) return;
    setConfirming(true);
    setError(null);
    const current = pendingAction;
    try {
      const res = await api.confirm(current.id, decision);
      applyResponse(res);
      // Keep the card visible (disabled) with its final state.
      setPendingAction(
        res.pending_action ?? { ...current, status: decision === "approve" ? "approved" : "rejected" },
      );
      void loadOrders();
      void loadConversations();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setConfirming(false);
    }
  }

  async function requestHandoff() {
    if (sending) return;
    if (!activeId) {
      await send(HANDOFF_MESSAGE);
      return;
    }
    setError(null);
    setSending(true);
    try {
      const h = await api.createHandoff(activeId, HANDOFF_REASON);
      setHandoff(h);
      setStatus("handed_off");
      await loadMessages(activeId, true);
      void loadConversations();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setSending(false);
    }
  }

  // Poll for operator replies while handed off.
  useInterval(
    () => {
      if (activeId) void loadMessages(activeId, true);
    },
    4000,
    status === "handed_off" && !!activeId,
  );

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    void send(input);
  }

  function onKeyDown(e: KeyboardEvent<HTMLTextAreaElement>) {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      void send(input);
    }
  }

  const handedOff = status === "handed_off";
  const closed = status === "closed";

  return (
    <div className="ox-app">
      <TopBar subtitle="Agent Playground" badgeCount={0} onToggleMobileNav={() => setSidebarOpen((v) => !v)} />
      <div className="ox-workspace-wrap">
        <div className="ox-workspace-frame ox-chat-frame">
          <div className="chat-layout">
        {/* Sidebar */}
        <aside className={`chat-sidebar ${sidebarOpen ? "open" : ""}`}>
          <button className="btn btn-primary btn-block" onClick={newConversation}>
            + Percakapan baru
          </button>
          <div className="sidebar-title">Riwayat percakapan</div>
          <ul className="conv-list">
            {conversations.length === 0 && <li className="muted small pad">Belum ada percakapan.</li>}
            {conversations.map((c) => (
              <li key={c.id}>
                <button
                  className={`conv-item ${c.id === activeId ? "active" : ""}`}
                  onClick={() => selectConversation(c.id)}
                >
                  <div className="conv-top">
                    <span className={`dot dot-${c.status}`} />
                    <span className="conv-status">{STATUS_LABEL[c.status] ?? c.status}</span>
                    <span className="conv-date">{formatDateTime(c.updated_at)}</span>
                  </div>
                  <div className="conv-last">{c.last_message || "(tanpa pesan)"}</div>
                </button>
              </li>
            ))}
          </ul>
        </aside>

        {/* Chat main */}
        <section className="chat-main">
          <div className="chat-header">
            <button className="btn btn-ghost btn-sm only-mobile" onClick={() => setSidebarOpen((v) => !v)}>
              ☰
            </button>
            <div className="chat-header-title">
              <div className="strong">{activeId ? "Percakapan" : "Percakapan baru"}</div>
              <div className="muted tiny">
                {activeId ? `${STATUS_LABEL[status]} · ${activeId}` : "Tanyakan apa saja tentang pesanan Anda"}
              </div>
            </div>
            <button
              className="btn btn-cs"
              onClick={() => void requestHandoff()}
              disabled={sending || handedOff || closed}
              title="Alihkan percakapan ke customer service manusia"
            >
              🎧 Hubungi customer service
            </button>
          </div>

          {handedOff && (
            <div className="banner banner-handoff">
              <strong>Percakapan dialihkan ke customer service</strong>
              {handoff ? ` (tiket ${handoff.ticket_id})` : ""}. Operator akan membalas di sini — halaman diperbarui
              otomatis.
            </div>
          )}
          {closed && <div className="banner banner-closed">Percakapan ini telah ditutup.</div>}

          <div className="msg-list" ref={listRef}>
            {loadingConv && <div className="muted center pad">Memuat percakapan…</div>}
            {!loadingConv && messages.length === 0 && !sending && (
              <div className="empty-chat">
                <div className="empty-icon">💬</div>
                <h3>Halo! Ada yang bisa kami bantu?</h3>
                <p className="muted">
                  AI Agent dapat memeriksa pesanan, menampilkan profil, membuat pesanan baru (dengan konfirmasi), dan
                  mengalihkan Anda ke customer service.
                </p>
              </div>
            )}
            {messages.map((m) => (
              <MessageBubble key={m.id} msg={m} toolEvents={toolEvents[m.id]} />
            ))}
            {pendingAction && (
              <ConfirmationCard action={pendingAction} busy={confirming} onDecide={(d) => void decide(d)} />
            )}
            {sending && <TypingIndicator />}
            {confirming && <TypingIndicator label="Memproses konfirmasi…" />}
          </div>

          {error && (
            <div className="alert alert-error chat-error">
              {error}
              <button className="alert-close" onClick={() => setError(null)} aria-label="Tutup">
                ×
              </button>
            </div>
          )}

          <div className="suggestions">
            {SUGGESTIONS.map((s) => (
              <button key={s} className="chip" disabled={sending || closed} onClick={() => void send(s)}>
                {s}
              </button>
            ))}
          </div>

          <form className="composer" onSubmit={onSubmit}>
            <textarea
              ref={inputRef}
              value={input}
              rows={1}
              maxLength={2000}
              placeholder={handedOff ? "Tulis pesan untuk customer service…" : "Tulis pesan…"}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={onKeyDown}
              disabled={closed}
            />
            <button className="btn btn-primary" type="submit" disabled={sending || !input.trim() || closed}>
              Kirim
            </button>
          </form>
        </section>

        {/* Right panel */}
        <aside className="chat-panel">
          <div className="tabs tabs-sm">
            <button className={panelTab === "orders" ? "active" : ""} onClick={() => setPanelTab("orders")}>
              Pesanan saya
            </button>
            <button className={panelTab === "products" ? "active" : ""} onClick={() => setPanelTab("products")}>
              Katalog
            </button>
          </div>
          {panelError && <div className="muted small pad">{panelError}</div>}
          {panelTab === "orders" && (
            <div className="panel-list">
              <div className="panel-actions">
                <button className="btn btn-ghost btn-sm" onClick={() => void loadOrders()}>
                  ↻ Muat ulang
                </button>
              </div>
              {orders === null && <div className="muted small pad">Memuat…</div>}
              {orders?.length === 0 && <div className="muted small pad">Belum ada pesanan.</div>}
              {orders?.map((o) => {
                const id = String(o.id ?? o["order_id"] ?? "");
                return (
                  <div key={id} className="panel-card">
                    <div className="panel-card-top">
                      <span className="strong">{id}</span>
                      {o.status && <span className={`pill pill-${o.status}`}>{o.status}</span>}
                    </div>
                    <div className="panel-card-sub">
                      <span>{formatIDR(typeof o.total_amount === "number" ? o.total_amount : null)}</span>
                      <span className="muted tiny">{formatDateTime(o.created_at)}</span>
                    </div>
                    <button className="link-btn" onClick={() => void send(`Cek pesanan ${id}`)} disabled={sending}>
                      Tanyakan ke agent →
                    </button>
                  </div>
                );
              })}
            </div>
          )}
          {panelTab === "products" && (
            <div className="panel-list">
              {products === null && <div className="muted small pad">Memuat…</div>}
              {products?.map((p) => (
                <div key={p.id} className="panel-card">
                  <div className="panel-card-top">
                    <span className="strong">{p.name}</span>
                  </div>
                  <div className="panel-card-sub">
                    <span>{formatIDR(p.price)}</span>
                    <span className="muted tiny">
                      {p.sku} · stok {formatNumber(p.stock_qty)}
                    </span>
                  </div>
                  <button
                    className="link-btn"
                    onClick={() => {
                      setInput(`Saya mau pesan 1 ${p.name} (${p.sku})`);
                      inputRef.current?.focus();
                    }}
                  >
                    Pesan via chat →
                  </button>
                </div>
              ))}
            </div>
          )}
        </aside>
          </div>
        </div>
      </div>
    </div>
  );
}
