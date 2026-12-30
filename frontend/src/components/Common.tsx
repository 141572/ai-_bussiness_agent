import type { ReactNode } from "react";

export function StatusPill({ status }: { status: string | null | undefined }) {
  if (!status) return <span className="muted">–</span>;
  return <span className={`pill pill-${status}`}>{status}</span>;
}

export function SectionHeader({
  title,
  subtitle,
  actions,
}: {
  title: string;
  subtitle?: string;
  actions?: ReactNode;
}) {
  return (
    <div className="section-header">
      <div>
        <h2>{title}</h2>
        {subtitle && <p className="muted small">{subtitle}</p>}
      </div>
      {actions && <div className="section-actions">{actions}</div>}
    </div>
  );
}

export function LoadState({ loading, error, empty }: { loading: boolean; error: string | null; empty?: boolean }) {
  if (error) return <div className="alert alert-error">{error}</div>;
  if (loading) return <div className="muted pad">Memuat…</div>;
  if (empty) return <div className="muted pad">Belum ada data.</div>;
  return null;
}

export function Mono({ children }: { children: ReactNode }) {
  return <span className="mono">{children}</span>;
}

export function shortId(id: string | null | undefined, n = 8): string {
  if (!id) return "–";
  return id.length > n + 2 ? `${id.slice(0, n)}…` : id;
}
