import { Fragment, type ReactNode } from "react";
import type { Message, ToolEvent } from "../types";
import { formatMs, formatTime } from "../format";

/** Minimal safe text formatter: newlines, **bold**, `code`. Never renders raw JSON objects. */
export function RichText({ text }: { text: string }) {
  let content = text ?? "";
  const trimmed = content.trim();
  if ((trimmed.startsWith("{") && trimmed.endsWith("}")) || (trimmed.startsWith("[") && trimmed.endsWith("]"))) {
    try {
      JSON.parse(trimmed);
      content = "Maaf, terjadi kendala saat menampilkan respons. Silakan coba lagi.";
    } catch {
      /* not JSON, render as text */
    }
  }
  const lines = content.split("\n");
  return (
    <>
      {lines.map((line, i) => (
        <Fragment key={i}>
          {renderInline(line)}
          {i < lines.length - 1 && <br />}
        </Fragment>
      ))}
    </>
  );
}

function renderInline(line: string): ReactNode[] {
  const out: ReactNode[] = [];
  const re = /(\*\*[^*]+\*\*|`[^`]+`)/g;
  let last = 0;
  let m: RegExpExecArray | null;
  let k = 0;
  while ((m = re.exec(line)) !== null) {
    if (m.index > last) out.push(line.slice(last, m.index));
    const tok = m[0];
    if (tok.startsWith("**")) out.push(<strong key={k++}>{tok.slice(2, -2)}</strong>);
    else out.push(<code key={k++}>{tok.slice(1, -1)}</code>);
    last = m.index + tok.length;
  }
  if (last < line.length) out.push(line.slice(last));
  return out;
}

const ROLE_LABEL: Record<Message["role"], string> = {
  user: "Anda",
  assistant: "AI Agent",
  operator: "Customer Service",
  system: "Sistem",
};

export function ToolChips({ events }: { events: ToolEvent[] }) {
  if (!events.length) return null;
  return (
    <div className="tool-chips">
      {events.map((ev, i) => {
        const ok = ev.status === "success";
        return (
          <span
            key={`${ev.tool_name}-${i}`}
            className={`tool-chip ${ok ? "tool-ok" : "tool-bad"}`}
            title={`${ev.tool_name} · ${ev.status}${ev.error_code ? ` · ${ev.error_code}` : ""}`}
          >
            <span className="tool-icon">{ok ? "✓" : ev.status === "timeout" ? "⏱" : "✕"}</span>
            {ev.label || ev.tool_name}
            <span className="tool-ms">{formatMs(ev.duration_ms)}</span>
            {!ok && <span className="tool-status">{ev.error_code || ev.status}</span>}
          </span>
        );
      })}
    </div>
  );
}

export function MessageBubble({ msg, toolEvents }: { msg: Message; toolEvents?: ToolEvent[] }) {
  if (msg.role === "system") {
    return (
      <div className="msg-system">
        <RichText text={msg.content} />
      </div>
    );
  }
  return (
    <div className={`msg-row msg-${msg.role}`}>
      <div className="msg-col">
        {toolEvents && toolEvents.length > 0 && <ToolChips events={toolEvents} />}
        <div className={`bubble bubble-${msg.role}`}>
          {msg.role !== "user" && <div className="bubble-author">{ROLE_LABEL[msg.role]}</div>}
          <div className="bubble-text">
            <RichText text={msg.content} />
          </div>
          <div className="bubble-time">{formatTime(msg.created_at)}</div>
        </div>
      </div>
    </div>
  );
}

export function TypingIndicator({ label = "Agent sedang memproses…" }: { label?: string }) {
  return (
    <div className="msg-row msg-assistant">
      <div className="bubble bubble-assistant typing">
        <span className="dots">
          <i />
          <i />
          <i />
        </span>
        <span className="typing-label">{label}</span>
      </div>
    </div>
  );
}
