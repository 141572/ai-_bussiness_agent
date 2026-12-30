import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api } from "../../api";
import { LoadState } from "../../components/Common";
import {
  IconBook,
  IconClock,
  IconCube,
  IconDotsVertical,
  IconExpand,
  IconLayers,
  IconNodeLink,
  IconShieldCheck,
  IconSparkEdit,
  IconSparkles,
  SharedFilesIllustration,
} from "../../components/Icons";
import { formatMs, formatNumber, formatPercent } from "../../format";
import { useInterval, useLoader } from "../../hooks";
import { PROMPT_PRESETS } from "./StudioExtras";

interface DashboardProps {
  presetId?: string;
  onSelectPreset?: (id: string) => void;
}

export default function Dashboard({ presetId = "data-analysis" }: DashboardProps) {
  const navigate = useNavigate();
  const { data: m, error, loading, reload } = useLoader(() => api.metrics());
  useInterval(() => void reload(true), 10000);

  const [envName, setEnvName] = useState<"Production" | "Staging" | "Sandbox">("Production");
  const [selectedModel, setSelectedModel] = useState("GPT - 4.0 Agent");
  const [promptText, setPromptText] = useState(
    "summarize the uploaded report, extract key risks and prepare and answer sheet.",
  );
  const [promptDraft, setPromptDraft] = useState("");
  const [guardrailText, setGuardrailText] = useState(
    "No hallucinated facts, no sensitive data leakage & no unsupported claims!",
  );
  const [guardrailDraft, setGuardrailDraft] = useState("");
  const [responseText, setResponseText] = useState(
    "Generate executive summary with all the key risks and recommend actions",
  );
  const [progress, setProgress] = useState(82);
  const [pulsing, setPulsing] = useState(false);
  const [expandedCanvas, setExpandedCanvas] = useState(false);
  const [showTelemetry, setShowTelemetry] = useState(false);
  const [notes, setNotes] = useState<string[]>([]);

  // Sync when user selects a Prompt Library item from the left sidebar
  useEffect(() => {
    if (presetId === "data-analysis") {
      setPromptText("summarize the uploaded report, extract key risks and prepare and answer sheet.");
      setGuardrailText("No hallucinated facts, no sensitive data leakage & no unsupported claims!");
      setResponseText("Generate executive summary with all the key risks and recommend actions");
      return;
    }
    const found = PROMPT_PRESETS.find((p) => p.id === presetId);
    if (found) {
      setPromptText(found.prompt);
      setGuardrailText(found.guardrail);
      setResponseText(found.response);
      triggerPulse();
    }
  }, [presetId]);

  function triggerPulse() {
    setPulsing(true);
    setProgress(34);
    setTimeout(() => setProgress(84), 260);
    setTimeout(() => setPulsing(false), 900);
  }

  function handlePromptSubmit(e: FormEvent) {
    e.preventDefault();
    const val = promptDraft.trim();
    if (!val) return;
    setPromptText(val);
    setPromptDraft("");
    setResponseText(`Executing instruction: "${val.slice(0, 78)}${val.length > 78 ? "…" : ""}"`);
    triggerPulse();
  }

  function handleGuardrailSubmit(e: FormEvent) {
    e.preventDefault();
    const val = guardrailDraft.trim();
    if (!val) return;
    setGuardrailText((prev) => `${prev} • ${val}`);
    setGuardrailDraft("");
    triggerPulse();
  }

  function handleAddNote() {
    const label =
      notes.length === 0
        ? "Human-in-the-loop order confirmation active"
        : notes.length === 1
          ? `p50 latency: ${m ? formatMs(m.response_latency_p50_ms) : "42 ms"}`
          : `Active sessions: ${m ? m.conversations_active : 3}`;
    setNotes((prev) => [...prev.slice(-2), label]);
  }

  // Compute Review Queue numbers (uses real counts when substantial, otherwise crisp studio baseline + live delta)
  const liveOpen = (m?.handoffs_open ?? 0) + (m?.webhook.retrying ?? 0) + (m?.tool_calls_error ?? 0);
  const queueTotal = liveOpen > 0 ? liveOpen + 14 : 17;
  const highCount = Math.max(1, Math.round(queueTotal * 0.53));
  const medCount = Math.max(1, Math.round(queueTotal * 0.29));
  const lowCount = Math.max(1, queueTotal - highCount - medCount);

  const newFilesCount = Math.max(3, m?.orders_created_via_agent ? m.orders_created_via_agent + 2 : 3);

  return (
    <div className="ox-overview">
      {/* ---- Top Workflow Timeline Canvas ---------------------------------- */}
      <section className={`ox-canvas-card ${expandedCanvas ? "expanded" : ""}`}>
        <header className="ox-canvas-header">
          <div className="ox-canvas-title">
            <IconClock size={16} />
            <span>Timeline</span>
            {notes.map((n, idx) => (
              <span key={idx} className="ox-note-chip">
                {n}
              </span>
            ))}
          </div>

          <div className="ox-canvas-actions">
            <button
              type="button"
              className="ox-env-btn"
              onClick={() =>
                setEnvName((e) => (e === "Production" ? "Staging" : e === "Staging" ? "Sandbox" : "Production"))
              }
            >
              <span className="muted">Environment:</span> <strong>{envName}</strong>
              <span className="ox-chevron">▾</span>
            </button>

            <div className="ox-team-pill" onClick={() => navigate("/admin/team")} title="View team members">
              <span className="muted">Team:</span>
              <div className="ox-avatar-stack">
                <span className="ox-mini-avatar av-1">A</span>
                <span className="ox-mini-avatar av-2">S</span>
                <span className="ox-mini-avatar av-3">AI</span>
              </div>
              <span className="ox-chevron">▾</span>
            </div>

            <button type="button" className="ox-add-note-btn" onClick={handleAddNote}>
              <span>Add Note</span>
              <span className="ox-plus">+</span>
            </button>
          </div>
        </header>

        <div className={`ox-canvas-stage ${pulsing ? "pulsing" : ""}`}>
          {/* Orthogonal dashed orange & neutral connectors */}
          <svg
            className="ox-connectors-svg"
            viewBox="0 0 960 390"
            preserveAspectRatio="none"
            aria-hidden="true"
          >
            {/* Model -> Prompt */}
            <path
              d="M 275 165 H 316 Q 326 165 326 155 V 104 Q 326 94 336 94 H 368"
              fill="none"
              stroke="#efa06b"
              strokeWidth="1.6"
              strokeDasharray="3.5 3.5"
            />
            {/* Memory -> Prompt */}
            <path
              d="M 275 316 H 326 Q 336 316 336 306 V 135 Q 336 125 346 125 H 368"
              fill="none"
              stroke="#efa06b"
              strokeWidth="1.6"
              strokeDasharray="3.5 3.5"
            />
            {/* Memory bottom subtle stem */}
            <path
              d="M 155 355 V 388"
              fill="none"
              stroke="#c7cbd4"
              strokeWidth="1.4"
              strokeDasharray="3 3"
            />
            {/* Prompt -> Guardrails vertical link */}
            <path
              d="M 505 196 V 235"
              fill="none"
              stroke="#d5d8e0"
              strokeWidth="1.4"
              strokeDasharray="3 3"
            />
            {/* Prompt -> LLM Response */}
            <path
              d="M 636 105 H 666 Q 676 105 676 115 V 212 Q 676 222 686 222 H 715"
              fill="none"
              stroke="#efa06b"
              strokeWidth="1.6"
              strokeDasharray="3.5 3.5"
            />
            {/* Guardrails -> LLM Response */}
            <path
              d="M 636 315 H 666 Q 676 315 676 305 V 222 H 715"
              fill="none"
              stroke="#efa06b"
              strokeWidth="1.6"
              strokeDasharray="3.5 3.5"
            />
          </svg>

          {/* Column 1: Model + Memory */}
          <div className="ox-node-col col-left">
            <div className="ox-node ox-node-model">
              <div className="ox-node-head">
                <div className="ox-node-title">
                  <IconCube size={15} />
                  <span>Model</span>
                </div>
                <button
                  type="button"
                  className="ox-dots-btn"
                  onClick={() => navigate("/admin/settings")}
                  title="Model & LLM settings"
                >
                  <IconDotsVertical size={15} />
                </button>
              </div>

              <div className="ox-model-inner">
                <ul className="ox-spec-list">
                  <li>
                    <span className="ox-dot ox-dot-green" />
                    <span>Model</span>
                  </li>
                  <li>
                    <span className="ox-dot ox-dot-yellow" />
                    <span>Tools</span>
                    {m && <span className="ox-spec-meta">{m.tool_calls_total} calls</span>}
                  </li>
                  <li>
                    <span className="ox-dot ox-dot-purple" />
                    <span>Memory</span>
                  </li>
                </ul>

                <div className="ox-select-wrap">
                  <select
                    value={selectedModel}
                    onChange={(e) => {
                      setSelectedModel(e.target.value);
                      triggerPulse();
                    }}
                    aria-label="Select Agent Model"
                  >
                    <option value="GPT - 4.0 Agent">GPT - 4.0 Agent</option>
                    <option value="Gemini 2.5 Flash">Gemini 2.5 Flash</option>
                    <option value="Deterministic Mock">Deterministic Mock</option>
                  </select>
                </div>
              </div>
            </div>

            <div className="ox-node ox-node-memory">
              <div className="ox-node-head">
                <div className="ox-node-title">
                  <IconBook size={15} />
                  <span>Memory</span>
                </div>
                <button
                  type="button"
                  className="ox-dots-btn"
                  onClick={() => navigate("/admin/memory")}
                  title="Inspect Memory Store"
                >
                  <IconDotsVertical size={15} />
                </button>
              </div>
              <button type="button" className="ox-retrieve-btn" onClick={() => navigate("/admin/memory")}>
                <span className="ox-dot ox-dot-slate" />
                <span>Retrieve Context</span>
                <span className="ox-arrow">→</span>
              </button>
            </div>
          </div>

          {/* Column 2: Prompt + Guardrails */}
          <div className="ox-node-col col-mid">
            <div className="ox-node ox-node-prompt">
              <div className="ox-node-head">
                <div className="ox-node-title">
                  <IconSparkEdit size={15} />
                  <span>Prompt</span>
                </div>
                <button
                  type="button"
                  className="ox-dots-btn"
                  onClick={() => navigate("/admin/templates")}
                  title="Open Prompt Library"
                >
                  <IconDotsVertical size={15} />
                </button>
              </div>
              <p className="ox-node-copy">{promptText}</p>
              <form onSubmit={handlePromptSubmit}>
                <input
                  className="ox-node-input"
                  placeholder="Type instruction..."
                  value={promptDraft}
                  onChange={(e) => setPromptDraft(e.target.value)}
                />
              </form>
              <span className="ox-node-port" aria-hidden="true">
                +
              </span>
            </div>

            <div className="ox-node ox-node-guardrails">
              <div className="ox-node-head">
                <div className="ox-node-title">
                  <IconShieldCheck size={15} />
                  <span>Guardrails</span>
                </div>
                <button
                  type="button"
                  className="ox-dots-btn"
                  onClick={() => navigate("/admin/audit")}
                  title="View Guardrail Audit Logs"
                >
                  <IconDotsVertical size={15} />
                </button>
              </div>
              <p className="ox-node-copy">{guardrailText}</p>
              <form onSubmit={handleGuardrailSubmit}>
                <input
                  className="ox-node-input"
                  placeholder="Add Guardrails..."
                  value={guardrailDraft}
                  onChange={(e) => setGuardrailDraft(e.target.value)}
                />
              </form>
            </div>
          </div>

          {/* Column 3: Dark LLM Response Card */}
          <div className="ox-node-col col-right">
            <div className="ox-node ox-node-response">
              <div className="ox-node-head">
                <div className="ox-node-title">
                  <IconSparkles size={15} />
                  <span>LLM Response</span>
                </div>
                <button
                  type="button"
                  className="ox-dots-btn dark"
                  onClick={() => navigate("/admin/conversations")}
                  title="Inspect Live Agent Conversations"
                >
                  <IconDotsVertical size={15} />
                </button>
              </div>
              <p className="ox-response-copy">{responseText}</p>
              <div className="ox-response-bar">
                <div className="ox-response-fill" style={{ width: `${progress}%` }} />
              </div>
            </div>
          </div>

          {/* Bottom-right floating canvas control bar */}
          <div className="ox-canvas-controls">
            <button
              type="button"
              title="Toggle Live Backend Telemetry"
              className={showTelemetry ? "active" : ""}
              onClick={() => setShowTelemetry((v) => !v)}
            >
              <IconLayers size={15} />
            </button>
            <button type="button" title="Simulate Workflow Pulse" onClick={triggerPulse}>
              <IconNodeLink size={15} />
            </button>
            <button
              type="button"
              title="Toggle Expanded Canvas"
              className={expandedCanvas ? "active" : ""}
              onClick={() => setExpandedCanvas((v) => !v)}
            >
              <IconExpand size={15} />
            </button>
          </div>
        </div>
      </section>

      {/* ---- Bottom 3 Studio Cards ----------------------------------------- */}
      <section className="ox-bottom-grid">
        {/* 1. Review Queue */}
        <article className="ox-widget-card" onClick={() => navigate("/admin/handoffs")} role="button" tabIndex={0}>
          <div className="ox-widget-head">
            <h3>Review Queue</h3>
            <span className="ox-dots-btn">
              <IconDotsVertical size={15} />
            </span>
          </div>

          <div className="ox-queue-metric">
            <span className="ox-queue-num">{queueTotal}</span>
            <span className="ox-queue-delta">+3 from yesterday</span>
          </div>

          <div className="ox-priority-chart">
            <div className="ox-priority-labels">
              <div className="ox-p-label p-high">
                <div>
                  <strong>{highCount}</strong> High
                </div>
                <i className="ox-stem stem-orange" />
              </div>
              <div className="ox-p-label p-med">
                <div>
                  <strong>{medCount}</strong> Medium
                </div>
                <i className="ox-stem stem-yellow" />
              </div>
              <div className="ox-p-label p-low">
                <div>
                  <strong>{lowCount}</strong> Low
                </div>
                <i className="ox-stem stem-green" />
              </div>
            </div>

            <div className="ox-segmented-bar">
              <span className="seg seg-orange" style={{ flex: 44 }} />
              <span className="seg seg-green" style={{ flex: 3 }} />
              <span className="seg seg-yellow" style={{ flex: 23 }} />
              <span className="seg seg-orange" style={{ flex: 5 }} />
              <span className="seg seg-orange-soft" style={{ flex: 3 }} />
              <span className="seg seg-green" style={{ flex: 8 }} />
              <span className="seg seg-track" style={{ flex: 28 }} />
            </div>
          </div>
        </article>

        {/* 2. Projects Time */}
        <article className="ox-widget-card" onClick={() => navigate("/admin/tools")} role="button" tabIndex={0}>
          <div className="ox-widget-head">
            <h3>Projects Time</h3>
            <span className="ox-dots-btn">
              <IconDotsVertical size={15} />
            </span>
          </div>

          <div className="ox-legend-row">
            <span>
              <i className="ox-dot ox-dot-orange" /> Market Scout
            </span>
            <span>
              <i className="ox-dot ox-dot-green" /> Support Flow
            </span>
            <span>
              <i className="ox-dot ox-dot-yellow" /> Content Forge
            </span>
          </div>

          <div className="ox-gantt">
            <div className="ox-gantt-grid">
              <span />
              <span />
              <span />
              <span />
              <span />
              <span />
            </div>
            <div className="ox-gantt-bars">
              <div className="ox-gbar-row">
                <div className="ox-gbar gbar-orange" style={{ marginLeft: "4%", width: "47%" }} />
              </div>
              <div className="ox-gbar-row">
                <div className="ox-gbar gbar-green" style={{ marginLeft: "59%", width: "37%" }} />
              </div>
              <div className="ox-gbar-row">
                <div className="ox-gbar gbar-yellow" style={{ marginLeft: "23%", width: "49%" }} />
              </div>
            </div>
            <div className="ox-gantt-axis">
              <span>9 am</span>
              <span>12 am</span>
              <span>2 am</span>
              <span>4 am</span>
              <span>6 am</span>
              <span>8 am</span>
            </div>
          </div>
        </article>

        {/* 3. Shared Files */}
        <article className="ox-widget-card" onClick={() => navigate("/admin/products")} role="button" tabIndex={0}>
          <div className="ox-widget-head">
            <h3>Shared Files</h3>
            <span className="ox-dots-btn">
              <IconDotsVertical size={15} />
            </span>
          </div>
          <div className="ox-shared-sub">
            <i className="ox-dot ox-dot-orange" />
            <span>{newFilesCount} New</span>
          </div>
          <div className="ox-shared-art">
            <SharedFilesIllustration />
          </div>
        </article>
      </section>

      {/* ---- Live Operational Telemetry Strip / Drawer --------------------- */}
      <section className="ox-telemetry-strip">
        <div className="ox-telemetry-bar">
          <div className="row gap wrap">
            <span className="ox-live-pill">
              <i className="ox-live-dot" /> Live Telemetry
            </span>
            {m && (
              <span className="muted small">
                {formatNumber(m.conversations_total)} percakapan · {formatNumber(m.tool_calls_total)} tool calls (
                {formatPercent(m.tool_success_rate)} sukses) · p50 {formatMs(m.response_latency_p50_ms)} ·{" "}
                {formatNumber(m.orders_created_via_agent)} order via agent
              </span>
            )}
          </div>
          <div className="row gap">
            <button type="button" className="btn btn-outline btn-sm" onClick={() => setShowTelemetry((v) => !v)}>
              {showTelemetry ? "Sembunyikan detail" : "Detail metrik"}
            </button>
            <button type="button" className="btn btn-outline btn-sm" onClick={() => void reload()}>
              ↻
            </button>
          </div>
        </div>

        <LoadState loading={loading && !m} error={error} />

        {showTelemetry && m && (
          <div className="ox-telemetry-body">
            <div className="metric-grid">
              <div className="metric-card">
                <div className="metric-label">Total Percakapan</div>
                <div className="metric-value">{formatNumber(m.conversations_total)}</div>
                <div className="metric-hint">
                  {formatNumber(m.conversations_active)} aktif · {formatNumber(m.conversations_handed_off)} handoff
                </div>
              </div>
              <div className="metric-card tone-good">
                <div className="metric-label">Tool Success Rate</div>
                <div className="metric-value">{formatPercent(m.tool_success_rate)}</div>
                <div className="metric-hint">
                  {formatNumber(m.tool_calls_success)} / {formatNumber(m.tool_calls_total)} panggilan
                </div>
              </div>
              <div className="metric-card">
                <div className="metric-label">Latensi p50 / p95</div>
                <div className="metric-value">{formatMs(m.response_latency_p50_ms)}</div>
                <div className="metric-hint">p95: {formatMs(m.response_latency_p95_ms)}</div>
              </div>
              <div className="metric-card tone-good">
                <div className="metric-label">Kepatuhan Konfirmasi</div>
                <div className="metric-value">{formatPercent(m.confirmation_compliance)}</div>
                <div className="metric-hint">{formatNumber(m.orders_created_via_agent)} pesanan dibuat</div>
              </div>
              <div className="metric-card">
                <div className="metric-label">Webhook Delivery</div>
                <div className="metric-value">{formatPercent(m.webhook.success_rate)}</div>
                <div className="metric-hint">
                  {formatNumber(m.webhook.success)} sukses · {formatNumber(m.webhook.retrying)} retry ·{" "}
                  {formatNumber(m.webhook.dead)} dead
                </div>
              </div>
            </div>

            {m.tool_by_name.length > 0 && (
              <div className="card table-wrap top-gap">
                <table className="table table-compact">
                  <thead>
                    <tr>
                      <th>Tool</th>
                      <th className="num">Total</th>
                      <th className="num">Sukses</th>
                      <th className="num">Error</th>
                      <th className="num">Success rate</th>
                      <th className="num">Rata-rata</th>
                      <th className="num">p95</th>
                    </tr>
                  </thead>
                  <tbody>
                    {m.tool_by_name.map((t) => (
                      <tr key={t.tool_name}>
                        <td className="mono">{t.tool_name}</td>
                        <td className="num">{formatNumber(t.total)}</td>
                        <td className="num">{formatNumber(t.success)}</td>
                        <td className="num">{formatNumber(t.error)}</td>
                        <td className="num">{t.total ? formatPercent(t.success / t.total) : "–"}</td>
                        <td className="num">{formatMs(t.avg_ms)}</td>
                        <td className="num">{formatMs(t.p95_ms)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  );
}
