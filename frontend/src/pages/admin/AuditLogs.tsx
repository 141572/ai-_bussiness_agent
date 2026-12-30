import { useState } from "react";
import { api } from "../../api";
import { LoadState, SectionHeader, StatusPill } from "../../components/Common";
import { compactMeta, formatDateTime, prettyJson } from "../../format";
import { useLoader } from "../../hooks";

export default function AuditLogs() {
  const { data, error, loading, reload } = useLoader(() => api.auditLogs(100));
  const [expanded, setExpanded] = useState<string | null>(null);
  const [filter, setFilter] = useState("");

  const rows = (data ?? []).filter((r) => {
    if (!filter) return true;
    const q = filter.toLowerCase();
    return [r.actor, r.action, r.resource_id ?? "", r.outcome].some((v) => v.toLowerCase().includes(q));
  });

  return (
    <div>
      <SectionHeader
        title="Audit log"
        subtitle="Jejak aksi penting (login, tool, pesanan, handoff, webhook). Metadata sudah disamarkan."
        actions={
          <>
            <input className="input-sm" placeholder="Filter…" value={filter} onChange={(e) => setFilter(e.target.value)} />
            <button className="btn btn-outline btn-sm" onClick={() => void reload()}>
              ↻ Muat ulang
            </button>
          </>
        }
      />
      <LoadState loading={loading && !data} error={error} />
      {data && (
        <div className="card table-wrap">
          <table className="table table-compact">
            <thead>
              <tr>
                <th>Waktu</th>
                <th>Aktor</th>
                <th>Aksi</th>
                <th>Resource</th>
                <th>Hasil</th>
                <th>Metadata</th>
              </tr>
            </thead>
            <tbody>
              {rows.length === 0 && (
                <tr>
                  <td colSpan={6} className="muted center">
                    Tidak ada log.
                  </td>
                </tr>
              )}
              {rows.map((r) => (
                <tr key={r.id}>
                  <td className="nowrap">{formatDateTime(r.timestamp)}</td>
                  <td>{r.actor}</td>
                  <td className="mono small">{r.action}</td>
                  <td className="mono small">{r.resource_id || "–"}</td>
                  <td>
                    <StatusPill status={r.outcome} />
                  </td>
                  <td className="meta-cell">
                    {expanded === r.id ? (
                      <pre className="meta-pre" onClick={() => setExpanded(null)}>
                        {prettyJson(r.metadata_redacted)}
                      </pre>
                    ) : (
                      <button className="link-btn meta-btn" onClick={() => setExpanded(r.id)} title="Klik untuk detail">
                        {compactMeta(r.metadata_redacted, 120)}
                      </button>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
