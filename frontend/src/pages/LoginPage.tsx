import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";
import { api, errorMessage } from "../api";
import { homePathFor, useAuth } from "../auth";
import { IconCube, IconShieldCheck, IconSparkles, OrchestrixLogo } from "../components/Icons";
import type { DemoAccount } from "../types";

export default function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const [demo, setDemo] = useState<DemoAccount[]>([]);
  const [demoError, setDemoError] = useState<string | null>(null);

  useEffect(() => {
    api
      .demoAccounts()
      .then(setDemo)
      .catch((e) => setDemoError(errorMessage(e)));
  }, []);

  async function doLogin(em: string, pw: string) {
    setError(null);
    setLoading(true);
    try {
      const user = await login(em, pw);
      navigate(homePathFor(user), { replace: true });
    } catch (e) {
      setError(errorMessage(e));
    } finally {
      setLoading(false);
    }
  }

  function onSubmit(e: FormEvent) {
    e.preventDefault();
    if (!email || !password) {
      setError("Email dan password wajib diisi.");
      return;
    }
    void doLogin(email, password);
  }

  return (
    <div className="ox-login-shell">
      <div className="ox-login-stage">
        {/* Left Studio Preview */}
        <section className="ox-login-hero">
          <div className="ox-brand">
            <OrchestrixLogo size={32} />
            <span className="ox-brand-name">Orchestrix</span>
          </div>

          <div className="ox-hero-copy">
            <span className="ox-kicker-pill">
              <i className="ox-dot ox-dot-orange" /> Production Agent Studio
            </span>
            <h1>Orchestrate AI agents with guardrails & human control.</h1>
            <p>
              Platform orkestrasi customer service & otomasi bisnis dengan tool-calling terverifikasi, konfirmasi
              eksplisit, antrian handoff operator, audit log, dan webhook HMAC-SHA256.
            </p>
          </div>

          {/* Mini Workflow Preview matching Orchestrix aesthetic */}
          <div className="ox-hero-preview">
            <div className="ox-mini-node ox-mini-model">
              <div className="ox-node-title">
                <IconCube size={14} /> <span>Model</span>
              </div>
              <div className="ox-mini-tags">
                <span>
                  <i className="ox-dot ox-dot-green" /> Model
                </span>
                <span>
                  <i className="ox-dot ox-dot-yellow" /> Tools
                </span>
                <span>
                  <i className="ox-dot ox-dot-purple" /> Memory
                </span>
              </div>
            </div>

            <div className="ox-mini-node ox-mini-guard">
              <div className="ox-node-title">
                <IconShieldCheck size={14} /> <span>Guardrails</span>
              </div>
              <p className="tiny muted">Human-in-the-loop confirmation, RBAC & PII redaction active.</p>
            </div>

            <div className="ox-mini-node ox-mini-dark">
              <div className="ox-node-title">
                <IconSparkles size={14} /> <span>LLM Response</span>
              </div>
              <p className="tiny">Order verified, webhook signed & executive summary ready.</p>
              <div className="ox-response-bar">
                <div className="ox-response-fill" style={{ width: "84%" }} />
              </div>
            </div>
          </div>
        </section>

        {/* Right Sign-In & Demo Accounts */}
        <section className="ox-login-panel">
          <form className="card login-card" onSubmit={onSubmit}>
            <h2>Masuk ke Workspace</h2>
            <p className="muted small">Gunakan akun Anda atau pilih akun demo satu-klik di bawah.</p>
            <label className="field top-gap">
              <span>Email</span>
              <input
                type="email"
                value={email}
                autoComplete="username"
                onChange={(e) => setEmail(e.target.value)}
                placeholder="admin@demo.local"
              />
            </label>
            <label className="field">
              <span>Password</span>
              <input
                type="password"
                value={password}
                autoComplete="current-password"
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
              />
            </label>
            {error && <div className="alert alert-error">{error}</div>}
            <button className="btn btn-primary btn-block" type="submit" disabled={loading}>
              {loading ? "Memproses…" : "Masuk →"}
            </button>
          </form>

          <div className="card demo-card">
            <div className="row between">
              <h3>Quick Demo Accounts</h3>
              <span className="ox-new-tag">1-Click</span>
            </div>
            <p className="muted small">Pilih peran untuk membuka Overview Studio (Admin), Handoff Queue, atau Agent Chat.</p>
            {demoError && <div className="muted small">Akun demo tidak tersedia ({demoError}).</div>}
            {!demoError && demo.length === 0 && <div className="muted small">Memuat…</div>}
            <ul className="demo-list">
              {demo.map((a) => (
                <li key={a.email} className="demo-item">
                  <button
                    type="button"
                    className="demo-fill"
                    onClick={() => {
                      setEmail(a.email);
                      setPassword(a.password);
                    }}
                  >
                    <span className="demo-label">{a.label}</span>
                    <span className="demo-email">{a.email}</span>
                  </button>
                  <span className={`role-badge role-${a.role}`}>{a.role}</span>
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    disabled={loading}
                    onClick={() => {
                      setEmail(a.email);
                      setPassword(a.password);
                      void doLogin(a.email, a.password);
                    }}
                  >
                    Masuk
                  </button>
                </li>
              ))}
            </ul>
          </div>
        </section>
      </div>
    </div>
  );
}
