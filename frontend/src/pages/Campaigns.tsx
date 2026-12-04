import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { api, type CampaignBrief, type Place } from "../api";
import { useAuth } from "../App";
import { REASON_LABEL, STATUS_LABEL } from "../labels";

export function CampaignsPage() {
  const { user } = useAuth();
  const navigate = useNavigate();
  const [rows, setRows] = useState<CampaignBrief[]>([]);
  const [places, setPlaces] = useState<Place[]>([]);
  const [error, setError] = useState("");
  const year = new Date().getFullYear();
  const [title, setTitle] = useState(`Инвентаризация основных средств ${year}`);
  const [reason, setReason] = useState("annual");
  const [asOf, setAsOf] = useState(`${year}-12-31`);
  const [start, setStart] = useState(`${year}-12-01`);
  const [end, setEnd] = useState(`${year}-12-20`);
  const [locationId, setLocationId] = useState("");
  const [orderNumber, setOrderNumber] = useState("");

  useEffect(() => {
    api.campaigns().then(setRows).catch((err: unknown) => setError(err instanceof Error ? err.message : "Не удалось загрузить"));
    api.locations().then(setPlaces).catch(() => undefined);
  }, []);

  async function create(event: { preventDefault: () => void }) {
    event.preventDefault();
    setError("");
    try {
      const created = await api.createCampaign({
        title,
        reason,
        as_of_date: asOf,
        start_date: start,
        end_date: end,
        location_id: locationId ? Number(locationId) : null,
        order_number: orderNumber || null,
      });
      navigate(`/campaigns/${created.id}`);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось создать");
    }
  }

  return (
    <>
      <h1>Инвентаризации</h1>
      <p className="lead">Черновики, открытые и закрытые описи. Создайте новую — затем соберите комиссию и откройте.</p>
      {error && <p className="msg bad">{error}</p>}
      <section className="panel">
      <table className="data">
        <thead>
          <tr>
            <th>Название</th>
            <th>Повод</th>
            <th>На дату</th>
            <th>Статус</th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.id}>
              <td>
                <Link to={`/campaigns/${row.id}`}>{row.title}</Link>
              </td>
              <td>{REASON_LABEL[row.reason] || row.reason}</td>
              <td>{row.as_of_date}</td>
              <td>{STATUS_LABEL[row.status] || row.status}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {rows.length === 0 && <p className="msg">Инвентаризаций пока нет.</p>}
      </section>
      {user && user.role !== "mol" && (
        <form className="panel" style={{ marginTop: 14 }} onSubmit={(event) => void create(event)}>
          <h2>Новая инвентаризация</h2>
          <label className="field">Название<input value={title} onChange={(event) => setTitle(event.target.value)} required /></label>
          <label className="field">
            Повод
            <select value={reason} onChange={(event) => setReason(event.target.value)}>
              {Object.entries(REASON_LABEL).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </label>
          <label className="field">По состоянию на<input type="date" value={asOf} onChange={(event) => setAsOf(event.target.value)} required /></label>
          <label className="field">Начало<input type="date" value={start} onChange={(event) => setStart(event.target.value)} required /></label>
          <label className="field">Окончание<input type="date" value={end} onChange={(event) => setEnd(event.target.value)} required /></label>
          <label className="field">
            Место
            <select value={locationId} onChange={(event) => setLocationId(event.target.value)}>
              <option value="">Все места</option>
              {places.map((place) => (
                <option key={place.id} value={place.id}>{place.name}</option>
              ))}
            </select>
          </label>
          <label className="field">Номер приказа<input value={orderNumber} onChange={(event) => setOrderNumber(event.target.value)} /></label>
          <button className="primary" type="submit">Создать черновик</button>
        </form>
      )}
    </>
  );
}
