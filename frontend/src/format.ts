const idr = new Intl.NumberFormat("id-ID", { style: "currency", currency: "IDR", maximumFractionDigits: 0 });
const num = new Intl.NumberFormat("id-ID");
const dt = new Intl.DateTimeFormat("id-ID", { dateStyle: "medium", timeStyle: "short" });
const tm = new Intl.DateTimeFormat("id-ID", { hour: "2-digit", minute: "2-digit" });

export function formatIDR(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "–";
  return idr.format(Number(value));
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "–";
  return num.format(Number(value));
}

export function formatPercent(value: number | null | undefined, digits = 1): string {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "–";
  return `${(Number(value) * 100).toFixed(digits).replace(".", ",")}%`;
}

export function formatMs(value: number | null | undefined): string {
  if (value === null || value === undefined || Number.isNaN(Number(value))) return "–";
  return `${num.format(Math.round(Number(value)))} ms`;
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "–";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? value : dt.format(d);
}

export function formatTime(value: string | null | undefined): string {
  if (!value) return "";
  const d = new Date(value);
  return Number.isNaN(d.getTime()) ? "" : tm.format(d);
}

/** Compact, readable rendering of redacted metadata objects (never a raw JSON dump). */
export function compactMeta(value: unknown, max = 160): string {
  if (value === null || value === undefined) return "–";
  if (typeof value !== "object") return String(value);
  const parts: string[] = [];
  const walk = (obj: unknown, prefix: string) => {
    if (obj && typeof obj === "object" && !Array.isArray(obj)) {
      for (const [k, v] of Object.entries(obj as Record<string, unknown>)) {
        walk(v, prefix ? `${prefix}.${k}` : k);
      }
    } else if (Array.isArray(obj)) {
      parts.push(`${prefix}=[${obj.length}]`);
    } else {
      parts.push(`${prefix}=${String(obj)}`);
    }
  };
  walk(value, "");
  const s = parts.join(" · ");
  return s.length > max ? `${s.slice(0, max)}…` : s || "–";
}

export function prettyJson(value: unknown): string {
  try {
    return JSON.stringify(value, null, 2);
  } catch {
    return String(value);
  }
}
