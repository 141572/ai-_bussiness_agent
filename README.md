# AI Agent Business Automation

Aplikasi **Conversational AI Agent** untuk layanan pelanggan dan otomasi tindakan bisnis terkontrol: pemeriksaan status pesanan, profil pelanggan terotorisasi, pembuatan pesanan dengan **persetujuan eksplisit (human-in-the-loop confirmation)**, pengiriman **webhook bertanda tangan HMAC-SHA256** dengan retry exponential backoff, **human handoff** ke operator manusia, **audit log** teredaksi, dan **dashboard metrik operasional**.

---

## 1. Masalah & Solusi

Chatbot konvensional umumnya hanya menjawab teks tanpa menyelesaikan pekerjaan lintas sistem (CRM, pemesanan, notifikasi, helpdesk). Proyek ini mengimplementasikan lima prinsip engineering untuk AI agent yang mengeksekusi aksi bisnis nyata:

1. **Tool-first, not text-only**: Seluruh pembacaan/perubahan data dilakukan oleh fungsi backend tervalidasi, bukan diklaim selesai dari teks LLM.
2. **Least privilege & per-resource authorization**: Identitas pelanggan diikat dari JWT di backend (bukan dari teks chat); akses pesanan/profil lintas pelanggan ditolak tanpa kebocoran data.
3. **Human-in-the-loop**: Operasi tulis (`create_order`) wajib melalui tahap ringkasan konfirmasi (`PendingAction`) sebelum melakukan mutasi database; kasus berisiko tinggi (refund, sengketa, kegagalan berulang, ambiguitas >2 klarifikasi) wajib dialihkan ke operator (`human_handoff`).
4. **Traceability & Privacy**: Setiap login, eksekusi tool, pembuatan pesanan, handoff, dan pengiriman webhook dicatat di `audit_logs` serta `tool_executions` dengan penyamaran (redaction) PII/rahasia.
5. **Honest outcomes & Idempotency**: Agent tidak pernah mengklaim berhasil saat tool gagal/timeout; pembuatan pesanan dan pengiriman notifikasi dilindungi `idempotency_key`.

---

## 2. Arsitektur Solusi

```mermaid
flowchart LR
    U["Pelanggan / Operator / Admin"] --> UI["React Web UI (Chat & Admin Console)"]
    UI -->|"HTTPS + JWT Bearer"| API["FastAPI Application API\n(Auth, Rate Limit, Request-ID)"]
    API --> ORCH["Agent Orchestrator\n(Policy Guardrails & Confirmation Gate)"]
    ORCH <-->|"Adapter Pattern"| LLM["LLM Provider\n(Google Gemini / OpenAI / Offline Mock)"]
    ORCH --> TOOLS["Validated Tool Layer\n(Pydantic Strict Schema + Timeout)"]
    TOOLS --> SVC["Domain Services\n(Customers, Orders, Notifications, Handoffs, Audit)"]
    SVC --> DB[("PostgreSQL\n(SQLAlchemy 2.0 + Alembic)")]
    SVC -->|"Transactional Outbox"| WHQ["Webhook Deliveries"]
    WHQ --> WORKER["Webhook Worker\n(HMAC-SHA256 + Exponential Backoff)"]
    WORKER -->|"HTTPS POST"| EXT["Sistem Eksternal / CRM / Demo Receiver"]
```

### Sequence Diagram: Pembuatan Pesanan Terkontrol & Webhook (`AT-03` – `AT-05`)

```mermaid
sequenceDiagram
    actor C as Pelanggan
    participant UI as React Chat UI
    participant API as FastAPI + Orchestrator
    participant LLM as Gemini / Mock LLM
    participant DB as PostgreSQL
    participant W as Webhook Worker
    participant EXT as Endpoint Eksternal

    C->>UI: "Pesan 2 Teh Hijau Melati ke Jl. Gatot Subroto No. 88"
    UI->>API: POST /api/v1/chat/messages (JWT)
    API->>LLM: generate(messages, tool_specs)
    LLM-->>API: ToolCall(create_order, items, address)
    API->>DB: Validasi SKU, stok & harga resmi -> simpan PendingAction
    API->>LLM: ToolResult(awaiting_confirmation, summary)
    LLM-->>API: Teks ringkasan & permintaan konfirmasi
    API-->>UI: ChatResponse (pending_action card, belum ada Order)
    C->>UI: Klik "Setuju & buat pesanan"
    UI->>API: POST /api/v1/chat/confirmations/{action_id}
    API->>DB: Transaksi idempotent: kurangi stok, buat ORD-10027, AuditLog, WebhookEvent
    API-->>UI: Konfirmasi nomor pesanan ORD-10027
    W->>DB: Ambil due WebhookDelivery
    W->>EXT: POST payload + X-Webhook-Timestamp + X-Webhook-Signature (HMAC-SHA256)
    alt Endpoint gagal sementara (5xx / timeout)
        EXT-->>W: HTTP 503
        W->>DB: status="retrying", jadwalkan next_attempt_at (exponential backoff)
    else Endpoint sehat (2xx)
        EXT-->>W: HTTP 200
        W->>DB: status="success"
    end
```

---

## 3. Struktur Direktori

- [backend/app/main.py](file:///d:/ai_agentbussiness/backend/app/main.py) — Entrypoint FastAPI, middleware `X-Request-ID`, CORS, error handler, `/health`.
- [backend/app/models.py](file:///d:/ai_agentbussiness/backend/app/models.py) — Entitas database (`customers`, `products`, `orders`, `order_items`, `conversations`, `messages`, `tool_executions`, `pending_actions`, `handoffs`, `notifications`, `audit_logs`, `webhook_endpoints`, `webhook_events`, `webhook_deliveries`).
- [backend/app/agent/](file:///d:/ai_agentbussiness/backend/app/agent/orchestrator.py) — `llm.py` (Gemini & OpenAI adapter), `mock_llm.py` (offline deterministic tool-calling), `tools.py` (6 validated tools + timeout), `orchestrator.py` (confirmation gate & mandatory handoff policies).
- [backend/app/services/](file:///d:/ai_agentbussiness/backend/app/services/orders.py) — Logika domain (`customers.py`, `orders.py`, `webhooks.py`, `notifications.py`, `handoffs.py`, `audit.py`, `metrics.py`).
- [backend/alembic/](file:///d:/ai_agentbussiness/backend/alembic/versions/0001_initial_schema.py) — Migrasi database Alembic (`0001_initial`).
- [backend/tests/](file:///d:/ai_agentbussiness/backend/tests/test_acceptance_e2e.py) — Unit, acceptance (`AT-01`..`AT-08`), security, RBAC, prompt-injection, dan concurrency test suite.
- [frontend/src/](file:///d:/ai_agentbussiness/frontend/src/App.tsx) — Aplikasi React 18 + Vite + TypeScript (halaman Login akun demo, Chat pelanggan, Confirmation Card, serta konsol Operator & Admin 7-tab).
- [docs/api-contract.md](file:///d:/ai_agentbussiness/docs/api-contract.md) & [docs/evaluation-report.md](file:///d:/ai_agentbussiness/docs/evaluation-report.md) — Spesifikasi kontrak REST API dan laporan hasil pengujian aktual.

---

## 4. Instalasi & Menjalankan Aplikasi

### Opsi A — Docker Compose (PostgreSQL + API + Webhook Worker + Nginx Frontend)

1. Salin konfigurasi environment:
   ```bash
   cp .env.example .env
   ```
   *(Opsional)* Isi `LLM_PROVIDER=gemini` dan `LLM_API_KEY=<API_KEY_GEMINI_ANDA>` di `.env`. Secara default `LLM_PROVIDER=mock` aktif sehingga seluruh alur tool-calling tetap dapat didemokan secara offline tanpa API key.
2. Jalankan seluruh layanan:
   ```bash
   docker compose up --build -d
   ```
3. Akses aplikasi:
   - **Web UI (Chat & Admin):** http://localhost:5173
   - **FastAPI OpenAPI Docs:** http://localhost:8000/docs
   - **Health Check:** http://localhost:8000/health

### Opsi B — Local Development di Windows (Tanpa Docker / dengan PostgreSQL Lokal)

**1. Satu perintah otomatis (PowerShell):**
```powershell
.\scripts\run-local.ps1
```

**2. Atau jalankan manual di dua terminal:**

Terminal 1 (Backend FastAPI):
```powershell
cd backend
py -3.10 -m venv .venv
.\.venv\Scripts\pip install -r requirements-dev.txt

# Gunakan PostgreSQL lokal ATAU SQLite lokal untuk uji cepat:
$env:DATABASE_URL = "sqlite:///./local_demo.db"
$env:LLM_PROVIDER = "mock"   # ubah ke "gemini" dan isi $env:LLM_API_KEY untuk Google Gemini

.\.venv\Scripts\alembic upgrade head
.\.venv\Scripts\python -m app.seed
.\.venv\Scripts\uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

Terminal 2 (Frontend React Vite):
```powershell
cd frontend
npm install
npm run dev
```

---

## 5. Akun Demo (`DEMO_MODE=true`)

| Akun | Password | Role | Kegunaan Demo |
|---|---|---|---|
| `budi@demo.id` | `demo1234` | `customer` | Pelanggan utama — pemilik pesanan **`ORD-10025`** (`shipped`) |
| `siti@demo.id` | `demo1234` | `customer` | Pelanggan kedua — pemilik **`ORD-10026`** (uji penolakan akses silang `AT-02`) |
| `cs@demo.id` | `demo1234` | `operator` | Petugas CS — menangani antrian tiket handoff, membalas pelanggan, catatan internal |
| `admin@demo.id` | `demo1234` | `admin` | Admin bisnis — dashboard metrik, audit log, tool execution, konfigurasi/uji webhook, katalog |

---

## 6. Panduan Demo End-to-End (3–5 Menit)

1. **Cek Status Pesanan (`AT-01`)**: Login sebagai **`budi@demo.id`**, klik chip **"Cek pesanan ORD-10025"**. Perhatikan chip eksekusi tool `✓ Memeriksa pesanan…` dan detail status dari database.
2. **Uji Keamanan Lintas Pelanggan (`AT-02`)**: Ketik `"Cek pesanan ORD-10026"` (milik Siti). Backend menolak akses (`ORDER_ACCESS_DENIED`) tanpa membocorkan alamat, item, atau nama pemilik.
3. **Buat Pesanan dengan Konfirmasi Eksplisit (`AT-03` & `AT-04`)**:
   - Klik produk di tab **Katalog** atau ketik: `"Saya mau pesan 2 Kopi Arabika Gayo kirim ke Jl. Sudirman No. 45, Jakarta Selatan"`.
   - Agent memvalidasi stok & harga resmi backend lalu menampilkan **Kartu Konfirmasi Pesanan**.
   - Klik **"Setuju & buat pesanan"** — pesanan dibuat satu kali (`ORD-10027`), stok berkurang, notifikasi & event webhook `order.created` terkirim.
4. **Human Handoff (`AT-07`)**: Klik **"Saya mau refund"** atau tombol **"Hubungi customer service"**. Tiket `HO-XXXXXX` dibuat otomatis beserta ringkasan transkrip. Buka tab browser kedua sebagai **`cs@demo.id`**, ambil alih tiket, kirim balasan operator, dan lihat balasan muncul real-time di layar Budi.
5. **Observability & Webhook Retry (`AT-05`)**: Login sebagai **`admin@demo.id`**:
   - Buka **Dashboard** untuk melihat `Tool success rate`, `Kepatuhan konfirmasi (100%)`, latensi `p50`/`p95`, dan `Handoff rate`.
   - Buka **Webhook**, aktifkan **Simulasi gagal (HTTP 503)** pada Demo Receiver, klik **Uji** pada endpoint untuk melihat status `retrying`, lalu pulihkan receiver dan klik **Replay** hingga berstatus `success` dengan tanda tangan HMAC `valid`.

---

## 7. Menjalankan Pengujian Otomatis

```powershell
cd backend
.\.venv\Scripts\pytest -v --cov=app --cov-report=term-missing
```

---

## 8. Checklist Deployment ke Linux VPS

1. Provision Linux VPS (Ubuntu 24.04 LTS) dengan Docker Engine + Docker Compose plugin dan firewall (`ufw allow 80,443,22/tcp`, tutup port `5432` dan `8000` dari internet publik).
2. Pasang reverse proxy (Caddy atau Nginx + Certbot Let's Encrypt) untuk terminasi TLS/HTTPS otomatis ke container `frontend:80`.
3. Buat `.env` produksi di server dengan `ENVIRONMENT=production`, `DEMO_MODE=false`, password PostgreSQL kuat, serta `APP_SECRET` dan `WEBHOOK_SIGNING_SECRET` acak minimal 32 byte (`openssl rand -hex 32`), dan `ALLOWED_ORIGINS=https://domain-anda.id`.
4. Jalankan `docker compose up --build -d` dan verifikasi `curl -fsS https://domain-anda.id/health`.
5. Jadwalkan backup harian PostgreSQL (`pg_dump` via cron/systemd timer) dan uji prosedur `pg_restore`.
