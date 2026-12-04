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
    try {
      const result = await api.scan(value);
      setFound(result.items);
      setCode("");
    } catch (err) {
      setFound(null);
      setError(err instanceof Error ? err.message : "Не удалось найти номер");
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
      setNote("Камера открыта, но браузер сам коды не читает. Сканер можно поставить в поле номера.");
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
        Введите старый инвентарный номер или считайте код. Сканер, который печатает цифры, работает прямо в этом поле.
      </p>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          void lookup(code);
        }}
      >
        <label>
          Старый или новый номер
          <input
            className="scan-input"
            value={code}
            onChange={(event) => setCode(event.target.value)}
            autoFocus
            autoCapitalize="off"
            autoCorrect="off"
            spellCheck={false}
            aria-label="Инвентарный номер"
          />
        </label>
        <div className="actions">
          <button type="submit">Найти</button>
          {cameraOn ? (
            <button type="button" className="quiet" onClick={() => stopRef.current?.()}>
              Закрыть камеру
            </button>
          ) : (
            <button type="button" className="quiet" onClick={() => void startCamera().catch(() => setError("Камера недоступна"))}>
              Открыть камеру
            </button>
          )}
        </div>
      </form>
      <video className="camera" ref={videoRef} hidden={!cameraOn} muted playsInline />
      {note && <p className="msg">{note}</p>}
      {error && <p className="msg bad">{error}</p>}
      <div aria-live="polite">
        {found && found.length === 0 && (
          <>
            <p className="msg">В учёте нет номера «{scanned}».</p>
            {user && user.role !== "mol" && (
              <UnknownForm
                scanned={scanned}
                campaign={campaign}
                categories={categories}
                places={places}
                people={people}
              />
            )}
          </>
        )}
        {found && found.length > 1 && <p>Найдено несколько объектов. Откройте нужную карточку из списка.</p>}
        {found?.map((asset) => (
          <FoundCard key={asset.id} asset={asset} campaign={campaign} categories={categories} viewerIsMol={user?.role === "mol"} />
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
        actual_qty: condition === "missing" ? 0 : 1,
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
    <article>
      <div className="plate">
        <div>
          <div className="num">{card.new_number || "Номер ещё не присвоен"}</div>
          <div>{card.name}</div>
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
        <div className="actions">
          <select aria-label="Категория" value={categoryId} onChange={(event) => setCategoryId(event.target.value)}>
            <option value="">Категория</option>
            {categories.filter((item) => item.active).map((item) => (
              <option key={item.id} value={item.id}>
                {item.code} — {item.name}
              </option>
            ))}
          </select>
          <button type="button" onClick={() => void assign()}>
            Присвоить номер
          </button>
        </div>
      )}
      <div className="actions">
        {card.new_number && (
          <a className="quiet" href={`/api/assets/${card.id}/label.png`} download={`${card.new_number}.png`}>
            Скачать наклейку
          </a>
        )}
        <Link to={`/assets/${card.id}`}>Открыть карточку</Link>
      </div>
      <label className="row">
        Фото
        <input
          type="file"
          accept="image/jpeg,image/png,image/webp"
          capture="environment"
          onChange={(event) => void upload(event.target.files?.[0])}
        />
      </label>
      <p className="msg">Снимок сожмётся при загрузке.</p>
      {!viewerIsMol && (
        <>
          <label className="row">
            Состояние
            <select value={condition} onChange={(event) => setCondition(event.target.value)}>
              {Object.entries(CONDITION_LABEL).map(([value, label]) => (
                <option key={value} value={value}>
                  {label}
                </option>
              ))}
            </select>
          </label>
          {campaign ? (
            <button type="button" onClick={() => void mark()}>
              Отметить наличие
            </button>
          ) : (
            <p className="msg">Чтобы отметка попала в опись, откройте инвентаризацию.</p>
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
    return <p className="msg">Чтобы завести неучтённый объект, сначала откройте инвентаризацию.</p>;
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
      <h2>Неучтённый объект</h2>
      <label className="row">
        Наименование
        <input value={name} onChange={(event) => setName(event.target.value)} required />
      </label>
      <label className="row">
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
      <label className="row">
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
      <label className="row">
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
      <button type="submit">Завести как неучтённый</button>
    </form>
  );
}
