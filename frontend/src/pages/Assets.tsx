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

  async function load(text: string) {
    setError("");
    try {
      const params = new URLSearchParams();
      if (text.trim()) params.set("q", text.trim());
      const data = await api.assets(params.toString() ? `?${params}` : "");
      setItems(data.items);
      setTotal(data.total);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось загрузить список");
    }
  }

  useEffect(() => {
    void load("");
  }, []);

  return (
    <>
      <h1>{user?.role === "mol" ? "Мои объекты" : "Объекты"}</h1>
      <p className="lead">
        {total === 0 ? "Пока ничего не найдено." : `В списке ${total}.`} Ищите по названию или номеру.
      </p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void load(query);
        }}
      >
        <label>
          Поиск
          <input value={query} onChange={(event) => setQuery(event.target.value)} />
        </label>
        <div className="actions">
          <button type="submit">Найти</button>
        </div>
      </form>
      {error && <p className="msg bad">{error}</p>}
      <table>
        <thead>
          <tr>
            <th>Новый номер</th>
            <th>Старый номер</th>
            <th>Наименование</th>
            <th>Место</th>
            <th>МОЛ</th>
          </tr>
        </thead>
        <tbody>
          {items.map((asset) => (
            <tr key={asset.id} className="link" onClick={() => navigate(`/assets/${asset.id}`)}>
              <td>{asset.new_number || "—"}</td>
              <td>{asset.old_number || "—"}</td>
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
