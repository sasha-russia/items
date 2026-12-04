import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { api, type Asset } from "../api";
import { useAuth } from "../App";

export function AssetsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<Asset[]>([]);
  const [total, setTotal] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function load(text: string) {
    setError("");
    setBusy(true);
    try {
      const params = new URLSearchParams();
      if (text.trim()) params.set("q", text.trim());
      const data = await api.assets(params.toString() ? `?${params}` : "");
      setItems(data.items);
      setTotal(data.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить список");
    } finally {
      setBusy(false);
    }
  }

  useEffect(() => {
    void load("");
  }, []);

  return (
    <>
      <h1>{user?.role === "mol" ? "Мои объекты" : "Объекты"}</h1>
      <p className="lead">
        {total === 0 ? "Пока пусто." : `Найдено: ${total}.`} Поиск по названию, старому или новому номеру.
      </p>

      <section className="panel">
        <form
          className="toolbar"
          onSubmit={(event) => {
            event.preventDefault();
            void load(query);
          }}
        >
          <input
            style={{ flex: "1 1 220px" }}
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            placeholder="Номер или название"
            aria-label="Поиск"
          />
          <button className="primary" type="submit" disabled={busy}>
            {busy ? "Ищу…" : "Найти"}
          </button>
        </form>
        {error && <p className="msg bad">{error}</p>}
      </section>

      <table className="data" style={{ marginTop: 14 }}>
        <thead>
          <tr>
            <th>Новый</th>
            <th>Старый</th>
            <th>Наименование</th>
            <th>Место</th>
            <th>МОЛ</th>
          </tr>
        </thead>
        <tbody>
          {items.map((asset) => (
            <tr key={asset.id} className="link" onClick={() => navigate(`/assets/${asset.id}`)}>
              <td className="mono">{asset.new_number || "—"}</td>
              <td className="mono">{asset.old_number || "—"}</td>
              <td>{asset.name}</td>
              <td>{asset.location_name || "—"}</td>
              <td>{asset.mol_name || "—"}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </>
  );
}
