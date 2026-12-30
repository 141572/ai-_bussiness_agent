import type { PendingAction } from "../types";
import { formatDateTime, formatIDR, formatNumber } from "../format";

interface Props {
  action: PendingAction;
  busy: boolean;
  onDecide: (decision: "approve" | "reject") => void;
}

const STATUS_TEXT: Record<PendingAction["status"], string> = {
  pending: "Menunggu konfirmasi Anda",
  approved: "Disetujui — pesanan dibuat",
  rejected: "Dibatalkan",
  expired: "Kedaluwarsa",
};

export default function ConfirmationCard({ action, busy, onDecide }: Props) {
  const { summary } = action;
  const decided = action.status !== "pending";
  return (
    <div className={`confirm-card status-${action.status}`}>
      <div className="confirm-head">
        <div>
          <div className="confirm-title">Konfirmasi pesanan</div>
          <div className="muted small">Berlaku hingga {formatDateTime(action.expires_at)}</div>
        </div>
        <span className={`pill pill-${action.status}`}>{STATUS_TEXT[action.status]}</span>
      </div>
      <table className="table table-compact">
        <thead>
          <tr>
            <th>Produk</th>
            <th className="num">Qty</th>
            <th className="num">Harga satuan</th>
            <th className="num">Subtotal</th>
          </tr>
        </thead>
        <tbody>
          {summary.items.map((it) => (
            <tr key={it.sku}>
              <td>
                {it.name}
                <div className="muted tiny">{it.sku}</div>
              </td>
              <td className="num">{formatNumber(it.quantity)}</td>
              <td className="num">{formatIDR(it.unit_price)}</td>
              <td className="num">{formatIDR(it.subtotal)}</td>
            </tr>
          ))}
        </tbody>
        <tfoot>
          <tr>
            <td colSpan={3}>Total</td>
            <td className="num total">{formatIDR(summary.total_amount)}</td>
          </tr>
        </tfoot>
      </table>
      <div className="confirm-address">
        <span className="muted small">Alamat pengiriman</span>
        <div>{summary.address || "–"}</div>
      </div>
      {!decided && (
        <div className="confirm-actions">
          <button className="btn btn-primary" disabled={busy} onClick={() => onDecide("approve")}>
            {busy ? "Memproses…" : "Setuju & buat pesanan"}
          </button>
          <button className="btn btn-outline" disabled={busy} onClick={() => onDecide("reject")}>
            Batal
          </button>
        </div>
      )}
    </div>
  );
}
