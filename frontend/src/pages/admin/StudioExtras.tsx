import { useNavigate } from "react-router-dom";
import { api } from "../../api";
import { useAuth } from "../../auth";
import { LoadState, SectionHeader, StatusPill } from "../../components/Common";
import { formatDateTime, formatMs, formatNumber, formatPercent } from "../../format";
import { useLoader } from "../../hooks";

export const PROMPT_PRESETS = [
  {
    id: "data-analysis",
    title: "Data Analysis",
    dot: "orange",
    badge: null,
    prompt: "Summarize customer order trends, extract fulfilment risks, and prepare an action sheet.",
    guardrail: "No hallucinated SKUs, verify stock & price from backend DB before order summary.",
    response: "Executive summary generated: 3 fulfilment risks flagged with recommended restock actions.",
  },
  {
    id: "team-shared",
    title: "Team Shared",
    dot: "green",
    badge: "star",
    prompt: "Periksa status pesanan pelanggan, validasi alamat pengiriman, dan eskalasi komplain refund ke CS.",
    guardrail: "Wajib konfirmasi eksplisit (Human-in-the-Loop) sebelum memanggil create_order.",
    response: "SOP CS aktif: cek profil & riwayat order otomatis, eskalasi tiket handoff untuk refund.",
  },
  {
    id: "task-prompts",
    title: "Task Prompts",
    dot: "yellow",
    badge: "new",
    prompt: "Audit pengiriman webhook gagal, jadwalkan exponential backoff retry, dan catat ke audit log.",
    guardrail: "Tandatangani setiap payload dengan HMAC-SHA256 dan samarkan PII di log.",
    response: "Pipeline webhook siap: verifikasi signature aktif dengan batas maksimum 5 percobaan retry.",
  },
] as const;

export function MemoryView() {
  const convs = useLoader(() => api.adminConversations());
  const metrics = useLoader(() => api.metrics());

  const totalMsgs = metrics.data?.messages_total ?? 0;
  const activeConvs = metrics.data?.conversations_active ?? 0;
  const usagePct = Math.min(96, Math.max(42, 78 + activeConvs * 3));

  return (
    <div>
      <SectionHeader
        title="Agent Memory & Context Store"
        subtitle="Riwayat konteks percakapan aktif, sliding window memori LLM, dan pengambilan profil pelanggan."
        actions={
          <button
            className="btn btn-outline btn-sm"
            onClick={() => {
              void convs.reload();
              void metrics.reload();
            }}
          >
            ↻ Muat ulang
          </button>
        }
      />
      <div className="metric-grid">
        <div className="metric-card">
          <div className="metric-label">Context Window Utilization</div>
          <div className="metric-value">{usagePct}%</div>
          <div className="metric-hint">Sliding window 20 pesan terakhir / sesi</div>
        </div>
        <div className="metric-card">
          <div className="metric-label">Total Pesan Tersimpan</div>
          <div className="metric-value">{formatNumber(totalMsgs)}</div>
          <div className="metric-hint">PostgreSQL persistent message store</div>
        </div>
        <div className="metric-card">
          <div className="metric-label">Sesi Konteks Aktif</div>
          <div className="metric-value">{formatNumber(activeConvs)}</div>
          <div className="metric-hint">Siap untuk Retrieve Context</div>
        </div>
        <div className="metric-card tone-good">
          <div className="metric-label">PII Redaction Guard</div>
          <div className="metric-value">Aktif</div>
          <div className="metric-hint">Email & nomor telepon disamarkan di log</div>
        </div>
      </div>

      <h3 className="group-title">Active Context Sessions</h3>
      <div className="card table-wrap">
        <LoadState loading={convs.loading && !convs.data} error={convs.error} empty={convs.data?.length === 0} />
        {convs.data && convs.data.length > 0 && (
          <table className="table table-compact">
            <thead>
              <tr>
                <th>Session ID</th>
                <th>Pelanggan</th>
                <th>Channel</th>
                <th>Status</th>
                <th className="num">Pesan di Memori</th>
                <th>Terakhir Diakses</th>
              </tr>
            </thead>
            <tbody>
              {convs.data.slice(0, 15).map((c) => (
                <tr key={c.id}>
                  <td className="mono small">{c.id.slice(0, 12)}…</td>
                  <td className="strong">{c.customer_name || c.customer_id || "Anonim"}</td>
                  <td>{c.channel}</td>
                  <td>
                    <StatusPill status={c.status} />
                  </td>
                  <td className="num">{formatNumber(c.message_count)}</td>
                  <td className="nowrap small">{formatDateTime(c.updated_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}

export function TemplatesView({ onSelectPreset }: { onSelectPreset: (id: string) => void }) {
  const navigate = useNavigate();
  return (
    <div>
      <SectionHeader
        title="Prompt Library & Workflow Templates"
        subtitle="Pilih template instruksi dan guardrails untuk dimuat langsung ke Orchestrix Workflow Canvas."
      />
      <div className="ox-template-grid">
        {PROMPT_PRESETS.map((p) => (
          <div key={p.id} className="card pad stack between">
            <div>
              <div className="row between gap">
                <div className="row gap">
                  <span className={`ox-dot ox-dot-${p.dot}`} />
                  <span className="strong">{p.title}</span>
                </div>
                {p.badge === "star" && <span className="ox-star">★ Shared</span>}
                {p.badge === "new" && <span className="ox-new-tag">New!</span>}
              </div>
              <p className="small top-gap">{p.prompt}</p>
              <div className="ox-guardrail-box tiny muted">🛡 {p.guardrail}</div>
            </div>
            <button
              type="button"
              className="btn btn-primary btn-sm top-gap"
              onClick={() => {
                onSelectPreset(p.id);
                navigate("/admin/dashboard");
              }}
            >
              Muat ke Canvas →
            </button>
          </div>
        ))}
      </div>
    </div>
  );
}

export function TeamView() {
  const handoffs = useLoader(() => api.handoffs());
  const openCount = (handoffs.data ?? []).filter((h) => h.status === "open").length;
  const assignedCount = (handoffs.data ?? []).filter((h) => h.status === "assigned").length;
  const resolvedCount = (handoffs.data ?? []).filter((h) => h.status === "resolved").length;

  const members = [
    { name: "Admin Orchestrix", email: "admin@demo.local", role: "admin", status: "active", focus: "Workflow & Guardrails" },
    { name: "Siti Operator CS", email: "operator@demo.local", role: "operator", status: "active", focus: "Handoff & Escalations" },
    { name: "AI Customer Agent", email: "agent://gemini-2.5-flash", role: "operator", status: "active", focus: "24/7 Tool-Calling Automation" },
  ];

  return (
    <div>
      <SectionHeader
        title="Team Members & Operators"
        subtitle="Kolaborasi antara AI Agent otomatis dan operator customer service manusia."
      />
      <div className="metric-grid">
        <div className="metric-card">
          <div className="metric-label">Tiket Menunggu (Open)</div>
          <div className="metric-value">{formatNumber(openCount)}</div>
        </div>
        <div className="metric-card">
          <div className="metric-label">Sedang Ditangani</div>
          <div className="metric-value">{formatNumber(assignedCount)}</div>
        </div>
        <div className="metric-card tone-good">
          <div className="metric-label">Diselesaikan Tim</div>
          <div className="metric-value">{formatNumber(resolvedCount)}</div>
        </div>
      </div>

      <h3 className="group-title">Workspace Roster</h3>
      <div className="card table-wrap">
        <table className="table">
          <thead>
            <tr>
              <th>Anggota</th>
              <th>Peran</th>
              <th>Fokus Operasional</th>
              <th>Status</th>
            </tr>
          </thead>
          <tbody>
            {members.map((m) => (
              <tr key={m.email}>
                <td>
                  <div className="strong">{m.name}</div>
                  <div className="muted tiny mono">{m.email}</div>
                </td>
                <td>
                  <span className={`role-badge role-${m.role}`}>{m.role}</span>
                </td>
                <td>{m.focus}</td>
                <td>
                  <StatusPill status={m.status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </div>
  );
}

export function SettingsView() {
  const { user } = useAuth();
  const health = useLoader(() => api.health());
  const metrics = useLoader(() => api.metrics(), [], );

  return (
    <div>
      <SectionHeader
        title="System & Runtime Settings"
        subtitle="Status kesehatan layanan backend, database PostgreSQL, provider LLM, dan kebijakan keamanan."
        actions={
          <button
            className="btn btn-outline btn-sm"
            onClick={() => {
              void health.reload();
              if (user?.role === "admin") void metrics.reload();
            }}
          >
            ↻ Cek Kesehatan
          </button>
        }
      />
      <LoadState loading={health.loading && !health.data} error={health.error} />
      {health.data && (
        <div className="metric-grid">
          <div className="metric-card tone-good">
            <div className="metric-label">API Status</div>
            <div className="metric-value">{health.data.status.toUpperCase()}</div>
            <div className="metric-hint">Versi {health.data.version}</div>
          </div>
          <div className="metric-card tone-good">
            <div className="metric-label">Database</div>
            <div className="metric-value">{health.data.database.toUpperCase()}</div>
            <div className="metric-hint">PostgreSQL 16 + SQLAlchemy 2</div>
          </div>
          <div className="metric-card">
            <div className="metric-label">LLM Provider</div>
            <div className="metric-value">{health.data.llm_provider}</div>
            <div className="metric-hint">Tool-calling & Guardrails aktif</div>
          </div>
          {metrics.data && (
            <div className="metric-card">
              <div className="metric-label">p50 / p95 Latency</div>
              <div className="metric-value">{formatMs(metrics.data.response_latency_p50_ms)}</div>
              <div className="metric-hint">
                p95 {formatMs(metrics.data.response_latency_p95_ms)} · Compliance{" "}
                {formatPercent(metrics.data.confirmation_compliance)}
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
