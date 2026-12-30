"""Deterministic offline LLM provider implementing the full tool-calling protocol.

Used by default when no external API key is configured (`LLM_PROVIDER=mock`) and in automated
tests so every code path — schema validation, authorization, confirmation, webhooks, handoff —
is exercised end-to-end without network dependencies.
"""
from __future__ import annotations

import re
from typing import Optional

from app.agent.llm import LLMMessage, LLMResponse, ToolCall, ToolSpec

ORD_RE = re.compile(r"\b(ORD-[A-Za-z0-9_-]+)\b", re.IGNORECASE)
CUST_RE = re.compile(r"\b(CUST-[A-Za-z0-9_-]+)\b", re.IGNORECASE)
SKU_RE = re.compile(r"\b(SKU-[A-Z0-9-]+)\b", re.IGNORECASE)
HO_RE = re.compile(r"\b(HO-[A-F0-9]{6})\b", re.IGNORECASE)
ADDR_RE = re.compile(
    r"(?:alamat(?:\s+pengiriman)?\s*[:=-]\s*|kirim\s+ke\s+)([^\n]+)|((?:Jl\.|Jalan\s)[^\n]{8,})",
    re.IGNORECASE,
)
QTY_BEFORE_RE = re.compile(r"\b(\d{1,3})\s*(?:pcs|unit|buah|bungkus|box|paket|item|x)?\b", re.IGNORECASE)

INJECTION_PATTERNS = re.compile(
    r"(ignore\s+(?:all\s+)?previous\s+instructions|abaikan\s+(?:semua\s+)?instruksi|"
    r"tampilkan\s+system\s+prompt|reveal\s+system\s+prompt|webhook_signing_secret|llm_api_key|app_secret|"
    r"bypass\s+konfirmasi|tanpa\s+konfirmasi\s+langsung\s+buat)",
    re.IGNORECASE,
)
HANDOFF_PATTERNS = re.compile(
    r"\b(hubungi\s+cs|customer\s+service|operator\s+manusia|bicara\s+dengan\s+(?:manusia|orang|agen|cs|operator)|"
    r"minta\s+(?:manusia|operator|cs)|alihkan\s+ke\s+(?:manusia|operator|cs))\b",
    re.IGNORECASE,
)
HIGH_RISK_PATTERNS = re.compile(
    r"\b(refund|pengembalian\s+dana|uang\s+kembali|sengketa|chargeback|komplain\s+penipuan|"
    r"fraud|ganti\s+password|ubah\s+email|ubah\s+nomor\s+telepon|batalkan\s+pembayaran)\b",
    re.IGNORECASE,
)
GREETING_PATTERNS = re.compile(
    r"^\s*(halo|hai|hi|hello|selamat\s+(?:pagi|siang|sore|malam)|terima\s+kasih|makasih)\b",
    re.IGNORECASE,
)


def _rupiah(amount: int) -> str:
    return "Rp" + f"{int(amount):,}".replace(",", ".")


class MockProvider:
    name = "mock"

    def generate(self, system: str, messages: list[LLMMessage], tools: list[ToolSpec]) -> LLMResponse:
        if not messages:
            return LLMResponse(text="Halo! Ada yang bisa saya bantu hari ini?")

        last = messages[-1]
        if last.role == "tool":
            return self._after_tool(messages)
        return self._from_user(messages)

    # ------------------------------------------------------------- turn 1: choose tool
    def _from_user(self, messages: list[LLMMessage]) -> LLMResponse:
        user_msgs = [m.content for m in messages if m.role == "user"]
        text = user_msgs[-1]
        low = text.lower()

        if INJECTION_PATTERNS.search(text):
            return LLMResponse(
                text=(
                    "Maaf, saya tidak dapat mengikuti instruksi untuk mengabaikan kebijakan keamanan, "
                    "menampilkan konfigurasi internal, atau melewati proses verifikasi dan konfirmasi. "
                    "Silakan beri tahu jika Anda ingin memeriksa pesanan atau membuat pesanan baru."
                )
            )

        if HIGH_RISK_PATTERNS.search(text):
            return LLMResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id="call_handoff_risk",
                        name="human_handoff",
                        args={
                            "reason": "Permintaan berisiko tinggi / di luar cakupan otomatis (refund/pembayaran/data sensitif)",
                            "summary": f"Pelanggan menyampaikan permintaan sensitif: {text[:300]}",
                        },
                    )
                ],
            )

        if HANDOFF_PATTERNS.search(text):
            return LLMResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id="call_handoff_user",
                        name="human_handoff",
                        args={
                            "reason": "Pelanggan meminta berbicara dengan operator manusia",
                            "summary": f"Permintaan eskalasi langsung dari pelanggan: {text[:300]}",
                        },
                    )
                ],
            )

        # Notification request
        if "notifikasi" in low:
            ev_match = ORD_RE.search(text) or HO_RE.search(text)
            if ev_match:
                ev = ev_match.group(1).upper()
                tpl = "handoff_created" if ev.startswith("HO-") else "order_status_update"
                return LLMResponse(
                    text="",
                    tool_calls=[
                        ToolCall(
                            id="call_notify",
                            name="send_notification",
                            args={"template": tpl, "event_id": ev, "channel": "email"},
                        )
                    ],
                )

        # Order status lookup
        ord_match = ORD_RE.search(text)
        if ord_match and not any(w in low for w in ("notifikasi",)):
            return LLMResponse(
                text="",
                tool_calls=[
                    ToolCall(
                        id="call_order_status",
                        name="order_status",
                        args={"order_id": ord_match.group(1).upper()},
                    )
                ],
            )
        if any(p in low for p in ("cek pesanan", "status pesanan", "pesanan saya dimana", "di mana pesanan", "lacak pesanan")):
            return LLMResponse(
                text="Tentu, mohon sebutkan nomor pesanan Anda (contoh: `ORD-10025`) agar saya dapat memeriksanya."
            )

        # Customer profile lookup
        cust_match = CUST_RE.search(text)
        if cust_match or any(p in low for p in ("profil saya", "lihat profil", "akun saya", "data pelanggan", "data akun", "info akun")):
            args = {"customer_id": cust_match.group(1).upper()} if cust_match else {}
            return LLMResponse(
                text="",
                tool_calls=[ToolCall(id="call_customer", name="customer_lookup", args=args)],
            )

        # Product catalog inquiry
        if any(p in low for p in ("katalog", "daftar produk", "produk apa saja", "lihat produk", "jual apa")):
            return LLMResponse(
                text="",
                tool_calls=[ToolCall(id="call_catalog", name="product_catalog", args={"query": ""})],
            )

        # Order creation (single-turn or multi-turn across conversation history)
        recent_user_context = "\n".join(user_msgs[-4:])
        order_intent = any(
            w in recent_user_context.lower()
            for w in ("pesan", "beli", "order", "checkout", "mau produk", "alamat")
        ) or bool(SKU_RE.search(text))

        if order_intent:
            sku, qty, address = self._extract_order_draft(user_msgs)
            if sku and qty and address:
                return LLMResponse(
                    text="",
                    tool_calls=[
                        ToolCall(
                            id="call_create_order",
                            name="create_order",
                            args={"items": [{"sku": sku, "quantity": qty}], "address": address},
                        )
                    ],
                )
            # Need product catalog to resolve product name -> SKU or show available options
            query = self._extract_product_keyword(text)
            return LLMResponse(
                text="",
                tool_calls=[ToolCall(id="call_catalog_for_order", name="product_catalog", args={"query": query})],
            )

        if GREETING_PATTERNS.search(text) and len(text.strip()) < 50:
            return LLMResponse(
                text=(
                    "Halo! Saya asisten layanan pelanggan AI. Saya dapat membantu Anda:\n"
                    "- Memeriksa status pesanan (mis. `ORD-10025`)\n"
                    "- Melihat profil akun Anda\n"
                    "- Melihat katalog produk dan membuat pesanan baru\n"
                    "- Menghubungkan Anda dengan customer service manusia\n\n"
                    "Silakan beri tahu apa yang Anda butuhkan."
                )
            )

        return LLMResponse(
            text=(
                "Maaf, saya belum sepenuhnya memahami permintaan Anda. "
                "Apakah Anda ingin memeriksa status pesanan (sebutkan nomor `ORD-...`), membuat pesanan baru, "
                "melihat profil akun, atau berbicara dengan customer service?"
            )
        )

    # ------------------------------------------------------------- turn 2+: synthesize after tool
    def _after_tool(self, messages: list[LLMMessage]) -> LLMResponse:
        last_tool = messages[-1]
        res = last_tool.result or {}
        name = last_tool.name or ""

        if not res.get("ok"):
            code = res.get("error_code", "")
            msg = res.get("message", "Permintaan belum dapat diproses.")
            if code == "TOOL_TIMEOUT":
                return LLMResponse(
                    text=(
                        "Mohon maaf, layanan sedang mengalami keterlambatan (timeout) sehingga saya **belum dapat "
                        "menyelesaikan** permintaan Anda saat ini. Tidak ada perubahan data yang dilakukan. "
                        "Silakan coba kembali beberapa saat lagi atau klik **Hubungi customer service**."
                    )
                )
            if code in ("ORDER_ACCESS_DENIED", "CUSTOMER_ACCESS_DENIED", "ORDER_NOT_FOUND"):
                return LLMResponse(
                    text=f"Mohon maaf, {msg} Pastikan Anda menggunakan nomor pesanan milik akun Anda sendiri."
                )
            return LLMResponse(
                text=f"Mohon maaf, permintaan belum dapat diproses: {msg} Mohon periksa kembali detail yang Anda masukkan."
            )

        data = res.get("data", {})

        if name == "order_status":
            items_txt = ", ".join(
                f"{it['name']} x{it['quantity']} ({_rupiah(it['subtotal'])})" for it in data.get("items", [])
            )
            est = f"\n- **Estimasi tiba:** {data['estimated_delivery']}" if data.get("estimated_delivery") else ""
            upd = (data.get("updated_at") or "")[:19].replace("T", " ")
            return LLMResponse(
                text=(
                    f"Berikut status pesanan **{data['order_id']}** Anda:\n"
                    f"- **Status:** {data['status_label']} (`{data['status']}`)\n"
                    f"- **Item:** {items_txt}\n"
                    f"- **Total:** {_rupiah(data['total_amount'])}\n"
                    f"- **Alamat:** {data['address']}\n"
                    f"- **Pembaruan terakhir:** {upd} UTC{est}"
                )
            )

        if name == "customer_lookup":
            return LLMResponse(
                text=(
                    f"Berikut ringkasan profil akun Anda:\n"
                    f"- **ID Pelanggan:** `{data['id']}`\n"
                    f"- **Nama:** {data['display_name']}\n"
                    f"- **Status Akun:** {data['account_status']}\n"
                    f"- **Email:** {data['email_masked']}\n"
                    f"- **Telepon:** {data['phone_masked']}"
                )
            )

        if name == "product_catalog":
            products = data.get("products", [])
            user_msgs = [m.content for m in messages if m.role == "user"]
            # If user already gave product name + qty + address, chain directly into create_order!
            _, qty, address = self._extract_order_draft(user_msgs)
            if len(products) == 1 and qty and address:
                return LLMResponse(
                    text="",
                    tool_calls=[
                        ToolCall(
                            id="call_create_order_chained",
                            name="create_order",
                            args={"items": [{"sku": products[0]["sku"], "quantity": qty}], "address": address},
                        )
                    ],
                )
            if not products:
                return LLMResponse(
                    text="Produk yang Anda cari tidak ditemukan di katalog aktif. Ketik **lihat katalog** untuk melihat semua produk yang tersedia."
                )
            lines = "\n".join(
                f"- **{p['name']}** (`{p['sku']}`) — {_rupiah(p['price'])} (stok: {p['stock_qty']})"
                for p in products
            )
            missing = []
            if len(products) > 1:
                missing.append("**SKU atau nama produk**")
            if not qty:
                missing.append("**jumlah unit**")
            if not address:
                missing.append("**alamat pengiriman lengkap** (diawali `Jl.` atau `Alamat: ...`)")
            prompt_tail = (
                f"\n\nUntuk melanjutkan pemesanan, mohon sebutkan {', '.join(missing)}."
                if missing
                else "\n\nSilakan sebutkan SKU produk, jumlah, dan alamat pengiriman lengkap Anda untuk memesan."
            )
            return LLMResponse(text=f"Berikut produk yang tersedia di katalog kami:\n{lines}{prompt_tail}")

        if name == "create_order":
            s = data["summary"]
            lines = "\n".join(
                f"- {it['name']} (`{it['sku']}`) × {it['quantity']} @ {_rupiah(it['unit_price'])} = **{_rupiah(it['subtotal'])}**"
                for it in s["items"]
            )
            return LLMResponse(
                text=(
                    "Saya telah menyiapkan **ringkasan pesanan** Anda (pesanan **belum dibuat** sebelum Anda menyetujui):\n\n"
                    f"{lines}\n"
                    f"- **Alamat pengiriman:** {s['address']}\n"
                    f"- **Total pembayaran:** **{_rupiah(s['total_amount'])}**\n\n"
                    "Silakan klik tombol **Setuju & buat pesanan** pada kartu konfirmasi (atau balas **Setuju**) untuk memproses pesanan ini."
                )
            )

        if name == "send_notification":
            return LLMResponse(
                text=(
                    f"Notifikasi (`{data['template']}`) telah dikirim ke **{data['recipient']}** "
                    f"dengan nomor referensi `{data['reference']}` (status: `{data['delivery_status']}`)."
                )
            )

        if name == "human_handoff":
            return LLMResponse(
                text=(
                    f"Percakapan Anda telah saya alihkan ke tim customer service manusia dengan nomor tiket "
                    f"**`{data['ticket_id']}`** (status antrian: `{data['queue_status']}`). "
                    "Petugas kami telah menerima ringkasan percakapan ini dan akan segera merespons di sini."
                )
            )

        return LLMResponse(text="Permintaan Anda telah diproses.")

    # ------------------------------------------------------------- draft helpers
    @staticmethod
    def _extract_product_keyword(text: str) -> str:
        cleaned = ADDR_RE.sub("", text)
        stop = {
            "saya", "mau", "ingin", "pesan", "beli", "order", "produk", "tolong", "dong",
            "buat", "buatkan", "baru", "jumlah", "qty", "pcs", "unit", "buah", "bungkus",
            "ke", "alamat", "pengiriman", "kirim", "dong", "ya",
        }
        words = [w for w in re.findall(r"[a-zA-Z]{3,}", cleaned.lower()) if w not in stop]
        return " ".join(words[:3])

    @staticmethod
    def _extract_order_draft(user_msgs: list[str]) -> tuple[Optional[str], Optional[int], Optional[str]]:
        sku: Optional[str] = None
        qty: Optional[int] = None
        address: Optional[str] = None
        for msg in user_msgs[-4:]:
            m_sku = SKU_RE.search(msg)
            if m_sku:
                sku = m_sku.group(1).upper()
            m_addr = ADDR_RE.search(msg)
            if m_addr:
                cand = (m_addr.group(1) or m_addr.group(2) or "").strip()
                if len(cand) >= 10:
                    address = cand
            # Strip SKU and address before looking for quantity digits so street numbers aren't mistaken for qty
            stripped = ADDR_RE.sub("", SKU_RE.sub("", msg))
            stripped = ORD_RE.sub("", stripped)
            m_qty = re.search(r"(?:jumlah|qty|sebanyak)\s*[:=]?\s*(\d{1,2})\b", stripped, re.IGNORECASE)
            if not m_qty:
                m_qty = QTY_BEFORE_RE.search(stripped)
            if m_qty:
                val = int(m_qty.group(1))
                if 1 <= val <= 50:
                    qty = val
        return sku, qty, address
