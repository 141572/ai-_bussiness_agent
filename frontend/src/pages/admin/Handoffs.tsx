import { useState, type FormEvent } from "react";
import { api, errorMessage } from "../../api";
import { useAuth } from "../../auth";
import { LoadState, SectionHeader, StatusPill } from "../../components/Common";
import { formatDateTime } from "../../format";
import { useInterval, useLoader } from "../../hooks";
import type { HandoffDetail } from "../../types";
import ConversationDetail from "./ConversationDetail";

export default function Handoffs() {
  const [status, setStatus] = useState("");
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const { data, setData, error, loading, reload } = useLoader(() => api.handoffs(status || undefined), [status]);
  useInterval(() => void reload(true), 5000);

  const selected = data?.find((h) => h.id === selectedId) ?? null;

  function upsert(h: HandoffDetail) {
    setData((prev) => (prev ? prev.map((x) => (x.id === h.id ? h : x)) : prev));
  }

  return (
    <div>
      <SectionHeader
        title="Antrian handoff"
        subtitle="Percakapan yang dialihkan ke customer service manusia."
        actions={
          <>
            <select value={status} onChange={(e) => setStatus(e.target.value)}>
              <option value="">Semua status</option>
              <option value="open">open</option>
              <option value="assigned">assigned</option>
              <option value="resolved">resolved</option>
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
          <ul className="queue">
            {data?.map((h) => (
              <li key={h.id}>
                <button className={`queue-item ${h.id === selectedId ? "active" : ""}`} onClick={() => setSelectedId(h.id)}>
                  <div className="queue-top">
                    <span className="mono strong">{h.ticket_id}</span>
                    <StatusPill status={h.status} />
                  </div>
                  <div className="queue-name">{h.customer_name || "Pelanggan"}</div>
                  <div className="queue-reason">{h.reason}</div>
                  <div className="muted tiny">
                    {formatDateTime(h.created_at)}
                    {h.assigned_to ? ` · ditangani ${h.assigned_to}` : ""}
                  </div>
                </button>
              </li>
            ))}
          </ul>
        </div>
        <div className="card split-detail">
          {selected ? (
            <HandoffPanel key={selected.id} handoff={selected} onUpdate={upsert} onRefresh={() => void reload(true)} />
          ) : (
            <div className="muted pad center">Pilih tiket untuk melihat detail.</div>
          )}
        </div>
      </div>
    </div>
  );
}

function HandoffPanel({
  handoff,
  onUpdate,
  onRefresh,
}: {
  handoff: HandoffDetail;
  onUpdate: (h: HandoffDetail) => void;
  onRefresh: () => void;
}) {
  const { user } = useAuth();
  const [note, setNote] = useState("");
  const [reply, setReply] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [flash, setFlash] = useState<string | null>(null);
  const [transcriptKey, setTranscriptKey] = useState(0);
  const resolved = handoff.status === "resolved";

  async function run(label: string, fn: () => Promise<void>) {
    setBusy(label);
    setError(null);
    setFlash(null);
    try {
      await fn();
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setBusy(null);
    }
  }

  const assign = () =>
    run("assign", async () => {
      onUpdate(await api.assignHandoff(handoff.id));
      setFlash("Tiket diambil alih.");
    });

  const resolve = () =>
    run("resolve", async () => {
      onUpdate(await api.resolveHandoff(handoff.id));
      setFlash("Tiket diselesaikan. Percakapan kembali ke AI.");
      setTranscriptKey((k) => k + 1);
      onRefresh();
    });

  const submitNote = (e: FormEvent) => {
    e.preventDefault();
    if (!note.trim()) return;
    void run("note", async () => {
      onUpdate(await api.addHandoffNote(handoff.id, note.trim()));
      setNote("");
    });
  };

  const submitReply = (e: FormEvent) => {
    e.preventDefault();
    if (!reply.trim()) return;
    void run("reply", async () => {
      await api.replyHandoff(handoff.id, reply.trim());
      setReply("");
      setFlash("Balasan terkirim ke pelanggan.");
      setTranscriptKey((k) => k + 1);
      onRefresh();
    });
  };

  return (
    <div className="handoff-panel">
      <div className="handoff-head">
        <div>
          <div className="mono strong">{handoff.ticket_id}</div>
          <div className="muted small">
            {handoff.customer_name || "Pelanggan"} · {formatDateTime(handoff.created_at)}
          </div>
        </div>
        <div className="row gap">
          <StatusPill status={handoff.status} />
          {!resolved && (
            <button
              className="btn btn-outline btn-sm"
              disabled={!!busy || handoff.assigned_to === user?.email || handoff.assigned_to === user?.display_name}
              onClick={() => void assign()}
            >
              {handoff.assigned_to ? "Ambil alih" : "Tangani"}
            </button>
          )}
          {!resolved && (
            <button className="btn btn-primary btn-sm" disabled={!!busy} onClick={() => void resolve()}>
              Selesaikan
            </button>
          )}
        </div>
      </div>

      <div className="handoff-info">
        <div>
          <span className="muted small">Alasan</span>
          <div>{handoff.reason}</div>
        </div>
        <div>
          <span className="muted small">Ringkasan</span>
          <div>{handoff.summary || "–"}</div>
        </div>
        <div>
          <span className="muted small">Ditangani oleh</span>
          <div>{handoff.assigned_to || "Belum ada"}</div>
        </div>
      </div>

      {error && <div className="alert alert-error">{error}</div>}
      {flash && <div className="alert alert-success">{flash}</div>}

      <div className="handoff-grid">
        <div>
          <h4>Transkrip</h4>
          <ConversationDetail key={transcriptKey} id={handoff.conversation_id} poll={!resolved} />
        </div>
        <div className="handoff-side">
          {!resolved && (
            <form className="stack" onSubmit={submitReply}>
              <h4>Balas pelanggan</h4>
              <textarea
                rows={3}
                value={reply}
                onChange={(e) => setReply(e.target.value)}
                placeholder="Tulis balasan sebagai customer service…"
              />
              <button className="btn btn-primary" disabled={!!busy || !reply.trim()}>
                {busy === "reply" ? "Mengirim…" : "Kirim balasan"}
              </button>
            </form>
          )}
          <form className="stack" onSubmit={submitNote}>
            <h4>Catatan internal</h4>
            <ul className="notes">
              {handoff.notes.length === 0 && <li className="muted small">Belum ada catatan.</li>}
              {handoff.notes.map((n, i) => (
                <li key={i}>
                  <div className="note-meta">
                    <strong>{n.author}</strong> · {formatDateTime(n.created_at)}
                  </div>
                  <div>{n.note}</div>
                </li>
              ))}
            </ul>
            <textarea rows={2} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Tambahkan catatan…" />
            <button className="btn btn-outline" disabled={!!busy || !note.trim()}>
              {busy === "note" ? "Menyimpan…" : "Simpan catatan"}
            </button>
          </form>
        </div>
      </div>
    </div>
  );
}
