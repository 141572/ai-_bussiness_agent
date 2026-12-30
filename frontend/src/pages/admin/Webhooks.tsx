import { useState, type FormEvent } from "react";
import { api, errorMessage } from "../../api";
import { LoadState, SectionHeader, StatusPill } from "../../components/Common";
import { compactMeta, formatDateTime, formatNumber } from "../../format";
import { useInterval, useLoader } from "../../hooks";

const ALL_EVENTS = ["order.created", "handoff.created", "handoff.resolved", "notification.sent", "webhook.test"];

export default function Webhooks() {
  const endpoints = useLoader(() => api.webhookEndpoints());
  const deliveries = useLoader(() => api.webhookDeliveries(100));
  const receiver = useLoader(() => api.demoReceiver());

  useInterval(() => {
    void deliveries.reload(true);
    void receiver.reload(true);
  }, 4000);

  const [url, setUrl] = useState("");
  const [description, setDescription] = useState("");
  const [selectedEvents, setSelectedEvents] = useState<string[]>(["order.created", "handoff.created", "webhook.test"]);
  const [busy, setBusy] = useState<string | null>(null);
  const [flash, setFlash] = useState<string | null>(null);
  const [err, setErr] = useState<string | null>(null);

  function toggleEvent(ev: string) {
    setSelectedEvents((prev) => (prev.includes(ev) ? prev.filter((x) => x !== ev) : [...prev, ev]));
  }

  async function act(key: string, fn: () => Promise<void>) {
    setBusy(key);
    setErr(null);
    setFlash(null);
    try {
      await fn();
    } catch (e) {
      setErr(errorMessage(e));
    } finally {
      setBusy(null);
    }
  }

  function onAddEndpoint(e: FormEvent) {
    e.preventDefault();
    if (!url.trim()) return;
    void act("add", async () => {
      await api.createWebhookEndpoint({
        url: url.trim(),
        description: description.trim() || undefined,
        event_types: selectedEvents,
      });
      setUrl("");
      setDescription("");
      setFlash("Endpoint webhook berhasil ditambahkan.");
      await endpoints.reload(true);
    });
  }

  return (
    <div>
      <SectionHeader
        title="Webhook & Integrasi"
        subtitle="Pengiriman event bertanda tangan HMAC-SHA256, retry exponential backoff, dan receiver simulasi."
        actions={
          <button
            className="btn btn-outline btn-sm"
            onClick={() => {
              void endpoints.reload();
              void deliveries.reload();
              void receiver.reload();
            }}
          >
            ↻ Muat ulang
          </button>
        }
      />

      {err && <div className="alert alert-error">{err}</div>}
      {flash && <div className="alert alert-success">{flash}</div>}

      <h3 className="group-title">Demo Webhook Receiver (Built-in)</h3>
      <div className="card pad">
        <div className="row between wrap gap">
          <div>
            <div className="strong">Simulasi kegagalan endpoint (AT-05 Retry Demo)</div>
            <div className="muted small">
              Saat aktif, receiver mengembalikan HTTP 503 sehingga delivery masuk ke antrian <code>retrying</code> dengan
              exponential backoff.
            </div>
          </div>
          <button
            className={`btn btn-sm ${receiver.data?.fail_mode ? "btn-danger" : "btn-outline"}`}
            disabled={busy === "failmode" || !receiver.data}
            onClick={() =>
              void act("failmode", async () => {
                const next = !receiver.data?.fail_mode;
                receiver.setData(await api.setDemoReceiver(next));
                setFlash(next ? "Mode gagal diaktifkan (HTTP 503)." : "Receiver kembali sehat (HTTP 200).");
              })
            }
          >
            {receiver.data?.fail_mode ? "⚠ Mode Gagal: AKTIF (Klik untuk pulihkan)" : "✓ Receiver Sehat (Simulasikan gagal)"}
          </button>
        </div>

        {receiver.data && receiver.data.received.length > 0 && (
          <div className="table-wrap top-gap">
            <table className="table table-compact">
              <thead>
                <tr>
                  <th>Diterima</th>
                  <th>Event ID</th>
                  <th>Tipe</th>
                  <th>Verifikasi HMAC</th>
                  <th>Payload</th>
                </tr>
              </thead>
              <tbody>
                {receiver.data.received.slice(0, 8).map((r, i) => (
                  <tr key={`${r.event_id}-${i}`}>
                    <td className="nowrap small">{formatDateTime(r.received_at)}</td>
                    <td className="mono small">{r.event_id}</td>
                    <td className="mono small">{r.event_type}</td>
                    <td>
                      <StatusPill status={r.signature_valid ? "valid" : "invalid"} />
                    </td>
                    <td className="meta-cell">{compactMeta(r.payload, 140)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <h3 className="group-title">Endpoint Terdaftar</h3>
      <div className="card pad">
        <form className="webhook-form" onSubmit={onAddEndpoint}>
          <div className="webhook-inputs">
            <input
              placeholder="https://example.com/webhooks/agent"
              value={url}
              onChange={(e) => setUrl(e.target.value)}
              required
            />
            <input
              placeholder="Deskripsi singkat (opsional)"
              value={description}
              onChange={(e) => setDescription(e.target.value)}
            />
            <button className="btn btn-primary btn-sm" type="submit" disabled={busy === "add" || !url.trim()}>
              + Tambah endpoint
            </button>
          </div>
          <div className="event-checks">
            {ALL_EVENTS.map((ev) => (
              <label key={ev} className="check-chip">
                <input type="checkbox" checked={selectedEvents.includes(ev)} onChange={() => toggleEvent(ev)} />
                <span className="mono tiny">{ev}</span>
              </label>
            ))}
          </div>
        </form>

        <LoadState loading={endpoints.loading && !endpoints.data} error={endpoints.error} empty={endpoints.data?.length === 0} />
        {endpoints.data && endpoints.data.length > 0 && (
          <div className="table-wrap top-gap">
            <table className="table table-compact">
              <thead>
                <tr>
                  <th>URL</th>
                  <th>Event</th>
                  <th>Status</th>
                  <th>Aksi</th>
                </tr>
              </thead>
              <tbody>
                {endpoints.data.map((ep) => (
                  <tr key={ep.id}>
                    <td>
                      <div className="mono small">{ep.url}</div>
                      {ep.description && <div className="muted tiny">{ep.description}</div>}
                    </td>
                    <td className="mono tiny">{ep.event_types.length ? ep.event_types.join(", ") : "semua"}</td>
                    <td>
                      <StatusPill status={ep.is_active ? "active" : "inactive"} />
                    </td>
                    <td className="nowrap">
                      <div className="row gap">
                        <button
                          className="btn btn-outline btn-sm"
                          disabled={!!busy}
                          onClick={() =>
                            void act(`test-${ep.id}`, async () => {
                              await api.testWebhook(ep.id);
                              setFlash("Event uji dikirim ke antrian delivery.");
                              await deliveries.reload(true);
                              await receiver.reload(true);
                            })
                          }
                        >
                          Uji
                        </button>
                        <button
                          className="btn btn-ghost btn-sm"
                          disabled={!!busy}
                          onClick={() =>
                            void act(`toggle-${ep.id}`, async () => {
                              await api.updateWebhookEndpoint(ep.id, { is_active: !ep.is_active });
                              await endpoints.reload(true);
                            })
                          }
                        >
                          {ep.is_active ? "Nonaktifkan" : "Aktifkan"}
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>

      <h3 className="group-title">Riwayat Delivery & Retry Queue</h3>
      <div className="card table-wrap">
        <LoadState
          loading={deliveries.loading && !deliveries.data}
          error={deliveries.error}
          empty={deliveries.data?.length === 0}
        />
        {deliveries.data && deliveries.data.length > 0 && (
          <table className="table table-compact">
            <thead>
              <tr>
                <th>Waktu</th>
                <th>Event</th>
                <th>Status</th>
                <th className="num">Percobaan</th>
                <th>HTTP / Error</th>
                <th>Retry Berikutnya</th>
                <th>Aksi</th>
              </tr>
            </thead>
            <tbody>
              {deliveries.data.map((d) => (
                <tr key={d.id}>
                  <td className="nowrap small">{formatDateTime(d.last_attempt_at || d.created_at)}</td>
                  <td>
                    <div className="mono small">{d.event_type}</div>
                    <div className="muted tiny mono">{d.event_id}</div>
                  </td>
                  <td>
                    <StatusPill status={d.status} />
                  </td>
                  <td className="num">{formatNumber(d.attempts)}</td>
                  <td className="mono small">
                    {d.last_status_code ?? "–"}
                    {d.last_error ? ` · ${d.last_error}` : ""}
                  </td>
                  <td className="nowrap small">{formatDateTime(d.next_attempt_at)}</td>
                  <td>
                    <button
                      className="btn btn-outline btn-sm"
                      disabled={!!busy}
                      onClick={() =>
                        void act(`replay-${d.id}`, async () => {
                          await api.replayDelivery(d.id);
                          setFlash(`Delivery ${d.id} dijadwalkan ulang.`);
                          await deliveries.reload(true);
                          await receiver.reload(true);
                        })
                      }
                    >
                      Replay
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        )}
      </div>
    </div>
  );
}
