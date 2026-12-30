import { useState, type FormEvent } from "react";
import { api, errorMessage } from "../../api";
import { LoadState, SectionHeader, StatusPill } from "../../components/Common";
import { formatIDR } from "../../format";
import { useLoader } from "../../hooks";
import type { AdminProduct } from "../../types";

export default function Products() {
  const { data, setData, error, loading, reload } = useLoader(() => api.adminProducts());
  const [flash, setFlash] = useState<string | null>(null);
  const [saveErr, setSaveErr] = useState<string | null>(null);

  // Add Product Form state
  const [showAdd, setShowAdd] = useState(true);
  const [sku, setSku] = useState("");
  const [name, setName] = useState("");
  const [price, setPrice] = useState("75000");
  const [stock, setStock] = useState("20");
  const [description, setDescription] = useState("");
  const [creating, setCreating] = useState(false);

  function replaceRow(updated: AdminProduct) {
    setData((prev) => (prev ? prev.map((p) => (p.id === updated.id ? updated : p)) : prev));
  }

  async function onCreate(e: FormEvent) {
    e.preventDefault();
    if (!sku.trim() || !name.trim()) return;
    setCreating(true);
    setSaveErr(null);
    setFlash(null);
    try {
      const created = await api.createProduct({
        sku: sku.trim().toUpperCase(),
        name: name.trim(),
        description: description.trim() || undefined,
        price: Number(price),
        stock_qty: Number(stock),
        is_active: true,
      });
      setData((prev) => (prev ? [...prev, created] : [created]));
      setSku("");
      setName("");
      setDescription("");
      setPrice("75000");
      setStock("20");
      setFlash(`Produk baru ${created.sku} (${created.name}) berhasil ditambahkan ke katalog.`);
    } catch (err) {
      setSaveErr(errorMessage(err));
    } finally {
      setCreating(false);
    }
  }

  return (
    <div>
      <SectionHeader
        title="Katalog Produk (Knowledge Base)"
        subtitle="Sumber kebenaran backend untuk validasi harga, stok, dan status aktif saat AI Agent membuat pesanan."
        actions={
          <div className="row gap">
            <button type="button" className="btn btn-primary btn-sm" onClick={() => setShowAdd((v) => !v)}>
              {showAdd ? "Tutup form" : "+ Tambah produk"}
            </button>
            <button type="button" className="btn btn-outline btn-sm" onClick={() => void reload()}>
              ↻ Muat ulang
            </button>
          </div>
        }
      />

      {saveErr && <div className="alert alert-error">{saveErr}</div>}
      {flash && <div className="alert alert-success">{flash}</div>}

      {showAdd && (
        <form className="card pad ox-product-form" onSubmit={onCreate}>
          <div className="strong small">Tambah Produk Baru ke Katalog</div>
          <div className="ox-product-grid">
            <label className="field-inline">
              <span className="muted tiny">Kode SKU (unik)</span>
              <input
                className="input-sm mono"
                placeholder="SKU-MATCHA-01"
                value={sku}
                onChange={(e) => setSku(e.target.value)}
                required
              />
            </label>
            <label className="field-inline">
              <span className="muted tiny">Nama Produk</span>
              <input
                className="input-sm"
                placeholder="Matcha Uji Ceremonial 100g"
                value={name}
                onChange={(e) => setName(e.target.value)}
                required
              />
            </label>
            <label className="field-inline">
              <span className="muted tiny">Harga (IDR)</span>
              <input
                type="number"
                className="input-sm"
                min={100}
                step={500}
                value={price}
                onChange={(e) => setPrice(e.target.value)}
                required
              />
            </label>
            <label className="field-inline">
              <span className="muted tiny">Stok Awal</span>
              <input
                type="number"
                className="input-sm"
                min={0}
                step={1}
                value={stock}
                onChange={(e) => setStock(e.target.value)}
                required
              />
            </label>
            <label className="field-inline">
              <span className="muted tiny">Deskripsi (opsional)</span>
              <input
                className="input-sm"
                placeholder="Bubuk matcha organik Jepang"
                value={description}
                onChange={(e) => setDescription(e.target.value)}
              />
            </label>
            <div className="field-inline field-submit">
              <button className="btn btn-primary btn-sm" type="submit" disabled={creating || !sku.trim() || !name.trim()}>
                {creating ? "Menambahkan…" : "+ Tambah produk"}
              </button>
            </div>
          </div>
        </form>
      )}

      <LoadState loading={loading && !data} error={error} empty={data?.length === 0} />
      {data && data.length > 0 && (
        <div className="card table-wrap">
          <table className="table">
            <thead>
              <tr>
                <th>SKU</th>
                <th>Nama Produk</th>
                <th>Harga (IDR)</th>
                <th>Stok</th>
                <th>Status</th>
                <th>Simpan</th>
              </tr>
            </thead>
            <tbody>
              {data.map((p) => (
                <ProductRow
                  key={p.id}
                  product={p}
                  onSaved={(u) => {
                    replaceRow(u);
                    setSaveErr(null);
                    setFlash(`Produk ${u.sku} berhasil diperbarui.`);
                  }}
                  onError={(msg) => {
                    setFlash(null);
                    setSaveErr(msg);
                  }}
                />
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

function ProductRow({
  product,
  onSaved,
  onError,
}: {
  product: AdminProduct;
  onSaved: (p: AdminProduct) => void;
  onError: (msg: string) => void;
}) {
  const [price, setPrice] = useState(String(product.price));
  const [stock, setStock] = useState(String(product.stock_qty));
  const [active, setActive] = useState(product.is_active);
  const [saving, setSaving] = useState(false);

  const dirty =
    Number(price) !== product.price || Number(stock) !== product.stock_qty || active !== product.is_active;

  async function save() {
    setSaving(true);
    try {
      const updated = await api.updateProduct(product.id, {
        price: Number(price),
        stock_qty: Number(stock),
        is_active: active,
      });
      onSaved(updated);
    } catch (e) {
      onError(errorMessage(e));
    } finally {
      setSaving(false);
    }
  }

  return (
    <tr>
      <td className="mono strong">{product.sku}</td>
      <td>
        <div>{product.name}</div>
        <div className="muted tiny">Saat ini: {formatIDR(product.price)}</div>
      </td>
      <td>
        <input
          type="number"
          className="input-sm num-input"
          min={100}
          step={500}
          value={price}
          onChange={(e) => setPrice(e.target.value)}
        />
      </td>
      <td>
        <input
          type="number"
          className="input-sm num-input"
          min={0}
          step={1}
          value={stock}
          onChange={(e) => setStock(e.target.value)}
        />
      </td>
      <td>
        <label className="row gap">
          <input type="checkbox" checked={active} onChange={(e) => setActive(e.target.checked)} />
          <StatusPill status={active ? "active" : "inactive"} />
        </label>
      </td>
      <td>
        <button className="btn btn-primary btn-sm" disabled={!dirty || saving} onClick={() => void save()}>
          {saving ? "Menyimpan…" : "Simpan"}
        </button>
      </td>
    </tr>
  );
}
