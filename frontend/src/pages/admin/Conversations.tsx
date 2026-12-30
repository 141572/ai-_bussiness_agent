import { useState } from "react";
import { api } from "../../api";
import { LoadState, SectionHeader, StatusPill } from "../../components/Common";
import { formatDateTime, formatNumber } from "../../format";
import { useLoader } from "../../hooks";
import ConversationDetail from "./ConversationDetail";

export default function Conversations() {
  const [status, setStatus] = useState("");
  const [selected, setSelected] = useState<string | null>(null);
  const { data, error, loading, reload } = useLoader(() => api.adminConversations(status || undefined), [status]);

  return (
    <div>
      <SectionHeader
        title="Percakapan"
        subtitle="Semua percakapan pelanggan beserta transkrip dan eksekusi tool."
        actions={
          <>
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">Semua status</option>
              <option value="active">active</option>
              <option value="handed_off">handed_off</option>
              <option value="closed">closed</option>
            </select>
            <button className="btn btn-outline btn-sm" onClick={() => void reload()}>
              ↻ Muat ulang
            </button>
          </>
        }
      />
      <div className="split">
        <div className="card split-list">
          <LoadState loading={loading && !data} error={error} empty={data?.length === 0} />
          {data && data.length > 0 && (
            <div className="table-wrap">
              <table className="table table-compact table-click">
                <thead>
                  <tr>
                    <th>Pelanggan</th>
                    <th>Status</th>
                    <th className="num">Pesan</th>
                    <th>Diperbarui</th>
                  </tr>
                </thead>
                <tbody>
                  {data.map((c) => (
                    <tr key={c.id} className={c.id === selected ? "selected" : ""} onClick={() => setSelected(c.id)}>
                      <td>
                        {c.customer_name || c.customer_id || "–"}
                        <div className="muted tiny mono">{c.id.slice(0, 8)}</div>
                      </td>
                      <td>
                        <StatusPill status={c.status} />
                      </td>
                      <td className="num">{formatNumber(c.message_count)}</td>
                      <td className="nowrap small">{formatDateTime(c.updated_at)}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </div>
        <div className="card split-detail">
          {selected ? (
            <ConversationDetail id={selected} />
          ) : (
            <div className="muted pad center">Pilih percakapan untuk melihat detail.</div>
          )}
        </div>
      </div>
    </div>
  );
}
