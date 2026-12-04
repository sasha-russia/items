import { useEffect, useRef, useState, type FormEvent } from "react";
import { Link } from "react-router-dom";
import { ApiError, api, type Asset, type CampaignBrief, type Category, type Place, type SessionUser } from "../api";
import { useAuth } from "../App";
import { CONDITION_LABEL, formatMoney } from "../labels";

export function ScanPage() {
  const { user } = useAuth();
  const [code, setCode] = useState("");
  const [found, setFound] = useState<Asset[] | null>(null);
  const [scanned, setScanned] = useState("");
  const [error, setError] = useState("");
  const [note, setNote] = useState("");
  const [busy, setBusy] = useState(false);
  const [campaign, setCampaign] = useState<CampaignBrief | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [places, setPlaces] = useState<Place[]>([]);
  const [people, setPeople] = useState<SessionUser[]>([]);
  const [cameraOn, setCameraOn] = useState(false);
  const videoRef = useRef<HTMLVideoElement>(null);
  const stopRef = useRef<(() => void) | null>(null);

  useEffect(() => {
    api.currentCampaign().then(setCampaign).catch(() => setCampaign(null));
    api.categories().then(setCategories).catch(() => undefined);
    api.locations().then(setPlaces).catch(() => undefined);
    if (user && user.role !== "mol") {
      api.users().then(setPeople).catch(() => undefined);
    }
    return () => stopRef.current?.();
  }, [user]);

  async function lookup(raw: string) {
    const value = raw.trim();
    if (!value) return;
    setError("");
    setNote("");
    setScanned(value);
    setBusy(true);
    try {
      const result = await api.scan(value);
      setFound(result.items);
      setCode("");
    } catch (err) {
      setFound(null);
      setError(err instanceof Error ? err.message : "Не удалось найти номер");
    } finally {
      setBusy(false);
    }
  }

  async function startCamera() {
    setError("");
    const stream = await navigator.mediaDevices.getUserMedia({ video: { facingMode: "environment" } });
    const video = videoRef.current;
    if (!video) return;
    video.srcObject = stream;
    await video.play();
    setCameraOn(true);
    let alive = true;
    stopRef.current = () => {
      alive = false;
      stream.getTracks().forEach((track) => track.stop());
      setCameraOn(false);
    };
    const Detector = window.BarcodeDetector;
    if (!Detector) {
      setNote("Камера открыта, но браузер сам коды не читает. Вставьте номер в поле выше.");
      return;
    }
    let detector: BarcodeDetector;
    try {
      detector = new Detector({ formats: ["qr_code", "code_128", "code_39", "ean_13"] });
    } catch {
      detector = new Detector({ formats: ["qr_code"] });
    }
    const tick = async () => {
      if (!alive) return;
      try {
        const hits = await detector.detect(video);
        const value = hits[0]?.rawValue;
        if (value) {
          stopRef.current?.();
          await lookup(value);
          return;
        }
      } catch {
        /* кадр ещё не готов */
      }
      if (alive) requestAnimationFrame(() => void tick());
    };
    void tick();
  }

  return (
    <>
      <h1>Осмотр</h1>
      <p className="lead">
        Главный экран комиссии: нашли объект по старому номеру или QR → присвоили новый → отметили наличие.
      </p>

      <section className="panel">
        {campaign ? (
          <p className="msg ok" style={{ marginTop: 0 }}>
            Открыта инвентаризация: {campaign.title}
          </p>
        ) : (
          <p className="msg" style={{ marginTop: 0 }}>
            Инвентаризация не открыта — поиск и номера работают, отметки наличия пока некуда писать.{" "}
            <Link to="/campaigns">К инвентаризациям</Link>
          </p>
        )}

        <form
          className="scan-box"
          onSubmit={(event) => {
            event.preventDefault();
            void lookup(code);
          }}
        >
          <label className="field" style={{ marginBottom: 0 }}>
            Старый или новый номер
            <input
              className="scan-input"
              value={code}
              onChange={(event) => setCode(event.target.value)}
              autoFocus
              autoCapitalize="off"
              autoCorrect="off"
              spellCheck={false}
              placeholder="МБ-00001 или старый номер"
              aria-label="Инвентарный номер"
            />
          </label>
          <div className="actions" style={{ marginTop: 0 }}>
            <button className="primary" type="submit" disabled={busy}>
              {busy ? "Ищу…" : "Найти"}
            </button>
            {cameraOn ? (
              <button type="button" className="quiet" onClick={() => stopRef.current?.()}>
                Закрыть камеру
              </button>
            ) : (
              <button
                type="button"
                className="quiet"
                onClick={() => void startCamera().catch(() => setError("Камера недоступна"))}
              >
                Камера
              </button>
            )}
          </div>
        </form>
        <video className="camera" ref={videoRef} hidden={!cameraOn} muted playsInline />
        {note && <p className="msg">{note}</p>}
        {error && <p className="msg bad">{error}</p>}
      </section>

      <div aria-live="polite">
        {found && found.length === 0 && (
          <section className="panel">
            <h2>Номера «{scanned}» нет</h2>
            <p className="lead">Если объект на месте — заведите его как неучтённый в открытой инвентаризации.</p>
            {user && user.role !== "mol" && (
              <UnknownForm
                scanned={scanned}
                campaign={campaign}
                categories={categories}
                places={places}
                people={people}
              />
            )}
          </section>
        )}
        {found && found.length > 1 && (
          <p className="msg">Найдено несколько объектов — выберите нужный.</p>
        )}
        {found?.map((asset) => (
          <FoundCard
            key={asset.id}
            asset={asset}
            campaign={campaign}
            categories={categories}
            viewerIsMol={user?.role === "mol"}
          />
        ))}
      </div>
    </>
  );
}

function FoundCard({
  asset,
  campaign,
  categories,
  viewerIsMol,
}: {
  asset: Asset;
  campaign: CampaignBrief | null;
  categories: Category[];
  viewerIsMol: boolean;
}) {
  const [card, setCard] = useState(asset);
  const [categoryId, setCategoryId] = useState(asset.category_id ? String(asset.category_id) : "");
  const [condition, setCondition] = useState(asset.condition || "ok");
  const [qty, setQty] = useState(String(asset.quantity ?? 1));
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");

  async function assign() {
    setError("");
    try {
      setCard(await api.assign(card.id, categoryId ? Number(categoryId) : undefined));
      setMessage("Номер присвоен. Можно печатать наклейку.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось присвоить номер");
    }
  }

  async function mark() {
    if (!campaign) return;
    setError("");
    try {
      await api.markLine(campaign.id, card.id, {
        actual_qty: condition === "missing" ? 0 : Math.max(0, Number(qty) || 0),
        condition,
        presence_method: "inspection",
      });
      setMessage("Наличие отмечено в открытой инвентаризации.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось отметить");
    }
  }

  async function upload(file: File | undefined) {
    if (!file) return;
    setError("");
    try {
      await api.uploadPhoto(card.id, file);
      setCard(await api.asset(card.id));
      setMessage("Фото сжато и сохранено.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось сохранить фото");
    }
  }

  return (
    <article className="panel" style={{ marginTop: 14 }}>
      <div className="tag">
        <div>
          <div className="num">{card.new_number || "без нового номера"}</div>
          <div className="name">{card.name}</div>
        </div>
        <div className="meta">
          <div>было {card.old_number || "—"}</div>
          <div>{card.location_name || "место не указано"}</div>
          <div>{card.mol_name || "МОЛ не указан"}</div>
          {!viewerIsMol && <div>остаточная {formatMoney(card.residual_value)}</div>}
        </div>
      </div>
      {message && <p className="msg ok">{message}</p>}
      {error && <p className="msg bad">{error}</p>}

      {!viewerIsMol && !card.new_number && (
        <div className="toolbar">
          <select aria-label="Категория" value={categoryId} onChange={(event) => setCategoryId(event.target.value)}>
            <option value="">Категория</option>
            {categories
              .filter((item) => item.active)
              .map((item) => (
                <option key={item.id} value={item.id}>
                  {item.code} — {item.name}
                </option>
              ))}
          </select>
          <button className="primary" type="button" onClick={() => void assign()}>
            Присвоить номер
          </button>
        </div>
      )}

      <div className="actions">
        {card.new_number && (
          <a className="quiet" href={`/api/assets/${card.id}/label.png`} download={`${card.new_number}.png`}>
            Наклейка
          </a>
        )}
        <Link className="quiet" to={`/assets/${card.id}`}>
          Карточка
        </Link>
      </div>

      <label className="field">
        Фото объекта
        <input
          type="file"
          accept="image/jpeg,image/png,image/webp"
          capture="environment"
          onChange={(event) => void upload(event.target.files?.[0])}
        />
      </label>

      {!viewerIsMol && (
        <>
          <label className="field">
            Состояние при осмотре
            <select value={condition} onChange={(event) => setCondition(event.target.value)}>
              {Object.entries(CONDITION_LABEL).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {(card.quantity ?? 1) > 1 && condition !== "missing" && (
            <label className="field">
              Найдено штук (по учёту {card.quantity})
              <input type="number" inputMode="numeric" min={0} value={qty} onChange={(event) => setQty(event.target.value)} />
            </label>
          )}
          {campaign ? (
            <button className="primary" type="button" onClick={() => void mark()}>
              Отметить наличие
            </button>
          ) : (
            <p className="msg">Открытой инвентаризации нет — отметку поставить нельзя.</p>
          )}
        </>
      )}
    </article>
  );
}

function UnknownForm({
  scanned,
  campaign,
  categories,
  places,
  people,
}: {
  scanned: string;
  campaign: CampaignBrief | null;
  categories: Category[];
  places: Place[];
  people: SessionUser[];
}) {
  const [name, setName] = useState("");
  const [categoryId, setCategoryId] = useState("");
  const [locationId, setLocationId] = useState("");
  const [molId, setMolId] = useState("");
  const [error, setError] = useState("");
  const [created, setCreated] = useState("");

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!campaign) return;
    setError("");
    try {
      const result = await api.unaccounted(campaign.id, {
        old_number: scanned,
        name,
        category_id: Number(categoryId),
        location_id: locationId ? Number(locationId) : null,
        mol_id: Number(molId),
      });
      setCreated(result.asset_id);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Не удалось завести объект");
    }
  }

  if (!campaign || campaign.status !== "open") {
    return <p className="msg">Сначала откройте инвентаризацию, затем заведите неучтённый объект.</p>;
  }
  if (created) {
    return (
      <p className="msg ok">
        Объект заведён как излишек. <Link to={`/assets/${created}`}>Открыть карточку</Link>
      </p>
    );
  }

  return (
    <form onSubmit={(event) => void submit(event)}>
      <label className="field">
        Наименование
        <input value={name} onChange={(event) => setName(event.target.value)} required />
      </label>
      <label className="field">
        Категория
        <select value={categoryId} onChange={(event) => setCategoryId(event.target.value)} required>
          <option value="">Выберите</option>
          {categories.map((item) => (
            <option key={item.id} value={item.id}>
              {item.code} — {item.name}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        Место
        <select value={locationId} onChange={(event) => setLocationId(event.target.value)}>
          <option value="">Не указано</option>
          {places.map((item) => (
            <option key={item.id} value={item.id}>
              {item.name}
            </option>
          ))}
        </select>
      </label>
      <label className="field">
        МОЛ
        <select value={molId} onChange={(event) => setMolId(event.target.value)} required>
          <option value="">Выберите</option>
          {people.map((item) => (
            <option key={item.id} value={item.id}>
              {item.full_name}
            </option>
          ))}
        </select>
      </label>
      {error && <p className="msg bad">{error}</p>}
      <button className="primary" type="submit">
        Завести как неучтённый
      </button>
    </form>
  );
}
