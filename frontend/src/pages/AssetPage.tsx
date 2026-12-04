import { useEffect, useState, type FormEvent } from "react";
import { useParams } from "react-router-dom";
import { PrintLabels } from "../components/PrintLabels";
import { api, type Asset, type Category, type Place, type SessionUser } from "../api";
import { useAuth } from "../App";
import { ACCOUNT_LABEL, CONDITION_LABEL, formatMoney, formatStamp } from "../labels";

export function AssetPage() {
  const { id = "" } = useParams();
  const { user } = useAuth();
  const [asset, setAsset] = useState<Asset | null>(null);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");

  async function reload() {
    setAsset(await api.asset(id));
  }

  useEffect(() => {
    reload().catch((err: unknown) => setError(err instanceof Error ? err.message : "Объект не найден"));
  }, [id]);

  if (!asset || !user) return <p className={error ? "msg bad" : undefined}>{error || "Загружаю карточку…"}</p>;
  const staff = user.role !== "mol";

  return (
    <>
      <div className="tag">
        <div>
          <div className="num">{asset.new_number || "Номер ещё не присвоен"}</div>
          <div className="name">{asset.name}</div>
        </div>
        <div className="meta">
          <div>было {asset.old_number || "—"}</div>
          <div>{asset.category_code ? `${asset.category_code} · ${asset.category_name}` : "без категории"}</div>
          <div>{asset.location_name || "место не указано"}</div>
          <div>{asset.mol_name || "МОЛ не указан"}</div>
          {asset.labeled_at && <div>на учёте с {formatStamp(asset.labeled_at)}</div>}
        </div>
      </div>
      <section className="panel">
        {staff && (
          <p className="lead" style={{ marginBottom: 10 }}>
            Остаточная {formatMoney(asset.residual_value)}. Учёт: {ACCOUNT_LABEL[asset.account_kind] || asset.account_kind}.
          </p>
        )}
        {message && <p className="msg ok">{message}</p>}
        {error && <p className="msg bad">{error}</p>}
        {asset.new_number && staff && (
          <PrintLabels
            assetIds={[asset.id]}
            pngHref={`/api/assets/${asset.id}/label.png`}
            pngName={`${asset.new_number}.png`}
            label={asset.labeled_at ? "Напечатать ещё раз" : "Печать наклейки"}
            onPrinted={() => void reload()}
          />
        )}
        <div className="photos">
          {asset.photos.map((photo) => (
            <img key={photo.id} src={`/api/assets/${asset.id}/photos/${photo.id}`} alt="" />
          ))}
        </div>
        <label className="field">
          Добавить фото
          <input
            type="file"
            accept="image/jpeg,image/png,image/webp"
            capture="environment"
            onChange={async (event) => {
              const file = event.target.files?.[0];
              if (!file) return;
              try {
                await api.uploadPhoto(asset.id, file);
                await reload();
                setMessage("Фото сжато и сохранено.");
              } catch (err) {
                setError(err instanceof Error ? err.message : "Не удалось сохранить фото");
              }
            }}
          />
        </label>
        <p className="msg">Снимок сожмётся при загрузке, исходник не хранится.</p>
      </section>
      {staff && <div style={{ marginTop: 14 }}><Editor asset={asset} onSaved={setAsset} onMessage={setMessage} onError={setError} /></div>}
    </>
  );
}

function Editor({
  asset,
  onSaved,
  onMessage,
  onError,
}: {
  asset: Asset;
  onSaved: (asset: Asset) => void;
  onMessage: (value: string) => void;
  onError: (value: string) => void;
}) {
  const { user } = useAuth();
  const [categories, setCategories] = useState<Category[]>([]);
  const [places, setPlaces] = useState<Place[]>([]);
  const [people, setPeople] = useState<SessionUser[]>([]);
  const [name, setName] = useState(asset.name);
  const [oldNumber, setOldNumber] = useState(asset.old_number || "");
  const [categoryId, setCategoryId] = useState(asset.category_id ? String(asset.category_id) : "");
  const [locationId, setLocationId] = useState(asset.location_id ? String(asset.location_id) : "");
  const [newPlace, setNewPlace] = useState("");
  const [molId, setMolId] = useState(asset.mol_id ? String(asset.mol_id) : "");
  const [condition, setCondition] = useState(asset.condition || "");
  const [note, setNote] = useState(asset.note || "");
  const [accountKind, setAccountKind] = useState(asset.account_kind);
  const [accountCode, setAccountCode] = useState(asset.account_code || "");
  const [initialCost, setInitialCost] = useState(asset.initial_cost || "");
  const [bookValue, setBookValue] = useState(asset.book_value || "");
  const [residual, setResidual] = useState(asset.residual_value || "");
  const [acquiredOn, setAcquiredOn] = useState(asset.acquired_on || "");

  useEffect(() => {
    api.categories().then(setCategories).catch(() => undefined);
    api.locations().then(setPlaces).catch(() => undefined);
    api.users().then(setPeople).catch(() => undefined);
  }, []);

  async function save(event: FormEvent) {
    event.preventDefault();
    onError("");
    try {
      let place = locationId ? Number(locationId) : null;
      if (newPlace.trim()) {
        const created = await api.createLocation(newPlace.trim());
        place = created.id;
        setPlaces(await api.locations());
        setLocationId(String(created.id));
        setNewPlace("");
      }
      const body: Record<string, unknown> = {
        name,
        old_number: oldNumber,
        category_id: categoryId ? Number(categoryId) : null,
        location_id: place,
        mol_id: molId ? Number(molId) : null,
        condition: condition || null,
        note,
      };
      if (user?.role === "admin") {
        body.account_kind = accountKind;
        body.account_code = accountCode || null;
        body.initial_cost = initialCost || null;
        body.book_value = bookValue || null;
        body.residual_value = residual || null;
        body.acquired_on = acquiredOn || null;
      }
      onSaved(await api.patchAsset(asset.id, body));
      onMessage("Карточка сохранена.");
    } catch (err) {
      onError(err instanceof Error ? err.message : "Не удалось сохранить");
    }
  }

  return (
    <form className="panel" onSubmit={(event) => void save(event)}>
      <h2>Карточка</h2>
      <label className="field">Наименование<input value={name} onChange={(event) => setName(event.target.value)} required /></label>
      <label className="field">Старый номер<input value={oldNumber} onChange={(event) => setOldNumber(event.target.value)} /></label>
      <label className="field">
        Категория
        <select value={categoryId} onChange={(event) => setCategoryId(event.target.value)}>
          <option value="">Не выбрана</option>
          {categories.map((item) => (
            <option key={item.id} value={item.id}>{item.code} — {item.name}</option>
          ))}
        </select>
      </label>
      <label className="field">
        Место
        <select value={locationId} onChange={(event) => setLocationId(event.target.value)}>
          <option value="">Не указано</option>
          {places.map((item) => (
            <option key={item.id} value={item.id}>{item.name}</option>
          ))}
        </select>
      </label>
      <label className="field">Новое место<input value={newPlace} onChange={(event) => setNewPlace(event.target.value)} /></label>
      <label className="field">
        МОЛ
        <select value={molId} onChange={(event) => setMolId(event.target.value)}>
          <option value="">Не указан</option>
          {people.map((item) => (
            <option key={item.id} value={item.id}>{item.full_name}</option>
          ))}
        </select>
      </label>
      <label className="field">
        Состояние
        <select value={condition} onChange={(event) => setCondition(event.target.value)}>
          <option value="">Не указано</option>
          {Object.entries(CONDITION_LABEL).map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </select>
      </label>
      <label className="field">Примечание<textarea value={note} onChange={(event) => setNote(event.target.value)} /></label>
      {user?.role === "admin" && (
        <>
          <label className="field">
            Вид учёта
            <select value={accountKind} onChange={(event) => setAccountKind(event.target.value)}>
              {Object.entries(ACCOUNT_LABEL).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </label>
          <label className="field">Счёт<input value={accountCode} onChange={(event) => setAccountCode(event.target.value)} /></label>
          <label className="field">Первоначальная<input value={initialCost} onChange={(event) => setInitialCost(event.target.value)} /></label>
          <label className="field">Балансовая<input value={bookValue} onChange={(event) => setBookValue(event.target.value)} /></label>
          <label className="field">Остаточная<input value={residual} onChange={(event) => setResidual(event.target.value)} /></label>
          <label className="field">Дата принятия<input type="date" value={acquiredOn} onChange={(event) => setAcquiredOn(event.target.value)} /></label>
        </>
      )}
      <div className="actions">
        <button className="primary" type="submit">Сохранить</button>
      </div>
    </form>
  );
}
