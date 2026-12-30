import { api } from "../../api";
import { LoadState, StatusPill } from "../../components/Common";
import { MessageBubble } from "../../components/ChatParts";
import { compactMeta, formatDateTime, formatMs } from "../../format";
import { useInterval, useLoader } from "../../hooks";
import type { ToolExecution } from "../../types";

export function ToolExecTable({ rows, showConversation = false }: { rows: ToolExecution[]; showConversation?: boolean }) {
  return (
    <div className="table-wrap">
      <table className="table table-compact">
        <thead>
          <tr>
            <th>Waktu</th>
            <th>Tool</th>
            <th>Status</th>
            <th className="num">Durasi</th>
            <th>Error</th>
            {showConversation && <th>Percakapan</th>}
            <th>Input (redacted)</th>
          </tr>
        </thead>
        <tbody>
          {rows.length === 0 && (
            <tr>
              <td colSpan={showConversation ? 7 : 6} className="muted center">
                Tidak ada eksekusi tool.
              </td>
            </tr>
          )}
          {rows.map((t) => (
            <tr key={t.id}>
              <td className="nowrap">{formatDateTime(t.created_at)}</td>
              <td className="mono">{t.tool_name}</td>
              <td>
                <StatusPill status={t.status} />
              </td>
              <td className="num">{formatMs(t.duration_ms)}</td>
              <td className="mono small">{t.error_code || "–"}</td>
              {showConversation && <td className="mono small">{t.conversation_id ? t.conversation_id.slice(0, 8) : "–"}</td>}
              <td className="meta-cell" title={compactMeta(t.input_redacted, 2000)}>
                {compactMeta(t.input_redacted)}
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** Full transcript + tool executions for one conversation (admin view). */
export default function ConversationDetail({ id, poll = false }: { id: string; poll?: boolean }) {
  const { data, error, loading, reload } = useLoader(() => api.adminConversation(id), [id]);
  useInterval(() => void reload(true), 4000, poll);

  if (!data) return <LoadState loading={loading} error={error} />;
  const c = data.conversation;
  return (
    <div className="conv-detail">
      <div className="detail-meta">
        <div>
          <span className="muted small">Pelanggan</span>
          <div className="strong">{c.customer_name || c.customer_id || "–"}</div>
        </div>
        <div>
          <span className="muted small">Status</span>
          <div>
            <StatusPill status={c.status} />
          </div>
        </div>
        <div>
          <span className="muted small">Channel</span>
          <div>{c.channel}</div>
        </div>
        <div>
          <span className="muted small">Dibuat</span>
          <div>{formatDateTime(c.created_at)}</div>
        </div>
        <button className="btn btn-ghost btn-sm" onClick={() => void reload()}>
          ↻
        </button>
      </div>
      {error && <div className="alert alert-error">{error}</div>}
      <div className="transcript">
        {data.messages.length === 0 && <div className="muted pad">Belum ada pesan.</div>}
        {data.messages.map((m) => (
          <MessageBubble key={m.id} msg={m} />
        ))}
      </div>
      {data.handoffs.length > 0 && (
        <div className="handoff-history">
          <h4>Riwayat handoff</h4>
          {data.handoffs.map((h) => (
            <div key={h.ticket_id} className="handoff-row">
              <span className="mono">{h.ticket_id}</span>
              <StatusPill status={h.status} />
              <span className="muted small">{h.reason}</span>
              <span className="muted tiny">{formatDateTime(h.created_at)}</span>
            </div>
          ))}
        </div>
      )}
      <h4>Eksekusi tool</h4>
      <ToolExecTable rows={data.tool_executions} />
    </div>
  );
}
