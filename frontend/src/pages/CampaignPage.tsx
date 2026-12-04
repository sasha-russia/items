import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { ApiError, api, download, type Campaign, type CampaignLine, type CampaignSummary, type SessionUser } from "../api";
import { useAuth } from "../App";
import { PrintLabels } from "../components/PrintLabels";
import {
  CONDITION_LABEL,
  QUALIFICATION_LABEL,
  RECOVERY_LABEL,
  STATUS_LABEL,
  VALUATION_LABEL,
  formatMoney,
} from "../labels";

export function CampaignPage() {
  const { id = "" } = useParams();
  const campaignId = Number(id);
  const { user } = useAuth();
  const [campaign, setCampaign] = useState<Campaign | null>(null);
  const [people, setPeople] = useState<SessionUser[]>([]);
  const [memberId, setMemberId] = useState("");
  const [chair, setChair] = useState(false);
  const [error, setError] = useState("");
  const [message, setMessage] = useState("");
  const [headName, setHeadName] = useState("");
  const [headDate, setHeadDate] = useState("");
  const [view, setView] = useState<LineView>("all");
  const [query, setQuery] = useState("");
  const [recovery, setRecovery] = useState("");
  const [limit, setLimit] = useState(PAGE);

  async function reload() {
    const data = await api.campaign(campaignId);
    setCampaign(data);
    setHeadName(data.head_name || "");
    setHeadDate(data.head_approved_on || "");
  }

  useEffect(() => {
    reload().catch((err: unknown) => setError(err instanceof Error ? err.message : "Не найдена"));
    if (user && user.role !== "mol") api.users().then(setPeople).catch(() => undefined);
  }, [campaignId, user]);

  if (!campaign) return <p>{error || "Загружаю инвентаризацию…"}</p>;
  const staff = user && user.role !== "mol";
  const needle = query.trim().toLowerCase();
  const lines = campaign.lines.filter(
    (line) =>
      matchesView(line, view) &&
      (!needle ||
        [line.name, line.old_number, line.new_number, line.location_name, line.mol_name]
          .some((value) => value?.toLowerCase().includes(needle))),
  );
  const myReceipts = new Set(campaign.receipts.filter((item) => item.user_id === user?.id).map((item) => item.kind));

  async function run(action: () => Promise<unknown>, ok: string) {
    setError("");
    setMessage("");
    try {
      await action();
      await reload();
      setMessage(ok);
    } catch (err) {
      setError(err instanceof ApiError ? err.items.join(" ") : err instanceof Error ? err.message : "Ошибка");
    }
  }

  return (
    <>
      <h1>{campaign.title}</h1>
      <p className="lead">
        {STATUS_LABEL[campaign.status]}. По состоянию на {campaign.as_of_date}. Срок {campaign.start_date} — {campaign.end_date}.
        {campaign.location_name ? ` Место: ${campaign.location_name}.` : " Все места."}
      </p>
      <section className="panel">
      {message && <p className="msg ok">{message}</p>}
      {error && <p className="msg bad">{error}</p>}
      {campaign.problems.length > 0 && (
        <ul>
          {campaign.problems.map((problem) => (
            <li key={problem}>{problem}</li>
          ))}
        </ul>
      )}
      {staff && campaign.status === "draft" && (
        <div className="actions">
          <button className="primary" type="button" onClick={() => void run(() => api.openCampaign(campaign.id), "Инвентаризация открыта.")}>
            Открыть инвентаризацию
          </button>
        </div>
      )}
      </section>
      {staff && (
        <section className="panel" style={{ marginTop: 14 }}>
          <h2>Комиссия</h2>
          {campaign.status !== "closed" && (
            <p className="msg" style={{ marginTop: 0 }}>
              Отметьте, кто фактически участвует. По умолчанию явка не отмечена: если отсутствует пятая часть
              комиссии или больше, результаты недействительны (п. 21 ФСБУ 28/2023).
            </p>
          )}
          <ul>
            {campaign.members.map((member) => (
              <li key={member.user_id}>
                {member.full_name}
                {member.is_chair ? " — председатель" : ""}
                {campaign.status !== "closed" && (
                  <label>
                    {" "}
                    <input
                      type="checkbox"
                      checked={member.present}
                      onChange={(event) =>
                        void run(
                          () => api.markPresence(campaign.id, member.user_id, event.target.checked),
                          "Явка обновлена.",
                        )
                      }
                    />{" "}
                    присутствует
                  </label>
                )}
              </li>
            ))}
          </ul>
          {campaign.status !== "closed" && (
            <form
              className="actions"
              onSubmit={(event) => {
                event.preventDefault();
                void run(() => api.addMember(campaign.id, Number(memberId), chair), "Состав обновлён.");
              }}
            >
              <select aria-label="Сотрудник" value={memberId} onChange={(event) => setMemberId(event.target.value)} required>
                <option value="">Сотрудник</option>
                {people.map((person) => (
                  <option key={person.id} value={person.id}>{person.full_name}</option>
                ))}
              </select>
              <label>
                <input type="checkbox" checked={chair} onChange={(event) => setChair(event.target.checked)} /> председатель
              </label>
              <button className="primary" type="submit">Добавить в комиссию</button>
            </form>
          )}
          <h2>Утверждение руководителем</h2>
          <form
            onSubmit={(event) => {
              event.preventDefault();
              void run(
                () => api.patchCampaign(campaign.id, { head_name: headName, head_approved_on: headDate || null }),
                "Решение руководителя записано.",
              );
            }}
          >
            <label className="field">ФИО руководителя<input value={headName} onChange={(event) => setHeadName(event.target.value)} /></label>
            <label className="field">Дата утверждения<input type="date" value={headDate} onChange={(event) => setHeadDate(event.target.value)} /></label>
            <button className="primary" type="submit">Сохранить</button>
          </form>
        </section>
      )}
      {staff && campaign.status === "open" && (
        <PaperReceipts campaign={campaign} canMark={user?.role === "admin" || campaign.members.some((m) => m.is_chair && m.user_id === user?.id)} run={run} />
      )}
      {user && campaign.lines.some((line) => line.mol_id === user.id) && campaign.status === "open" && (
        <section className="panel" style={{ marginTop: 14 }}>
          <h2>Расписки МОЛ</h2>
          <div className="actions" style={{ marginTop: 0 }}>
            <button
              type="button"
              disabled={myReceipts.has("documents")}
              onClick={() => void run(() => api.receipt(campaign.id, "documents"), "Расписка о документах подписана.")}
            >
              Подписать расписку о документах
            </button>
            <button
              type="button"
              disabled={myReceipts.has("acceptance")}
              onClick={() => void run(() => api.receipt(campaign.id, "acceptance"), "Расписка о приёмке подписана.")}
            >
              Подписать расписку о приёмке
            </button>
          </div>
        </section>
      )}
      <section className="panel" style={{ marginTop: 14 }}>
        <h2>Сверка перечня с фактом</h2>
        {campaign.summary && <Reconciliation summary={campaign.summary} view={view} onView={setView} />}
        <label className="field" style={{ maxWidth: 420 }}>
          Поиск по описи
          <input type="search" value={query} placeholder="номер, наименование, место" onChange={(event) => setQuery(event.target.value)} />
        </label>
        <p className="msg" style={{ marginTop: 0 }}>Показано строк: {lines.length}</p>
        {staff && campaign.status === "open" && campaign.summary && campaign.summary.unchecked > 0 && (
          <div className="actions" style={{ marginTop: 0, alignItems: "end" }}>
            <label className="field" style={{ margin: 0, minWidth: 260 }}>
              Стоимость недостач
              <select value={recovery} onChange={(event) => setRecovery(event.target.value)}>
                <option value="">решу позже по каждой строке</option>
                {Object.entries(RECOVERY_LABEL).map(([value, label]) => (
                  <option key={value} value={value}>{label}</option>
                ))}
              </select>
            </label>
            <button
              type="button"
              className="danger"
              onClick={() => {
                const count = campaign.summary?.unchecked ?? 0;
                if (!window.confirm(`Отметить ${count} непроверенных позиций как «нет на месте»? Делайте это только после обхода всех помещений.`)) return;
                void run(() => api.markMissing(campaign.id, recovery || null), "Непроверенные отмечены как «нет на месте».");
              }}
            >
              Обход закончен: непроверенные — «нет на месте»
            </button>
          </div>
        )}
        <div className="table-scroll">
        <table className="data lines">
          <thead>
            <tr>
              <th>Объект</th>
              <th>Учёт</th>
              <th>Факт</th>
            </tr>
          </thead>
          <tbody>
            {lines.slice(0, limit).map((line) => (
              <LineEditor
                key={line.id}
                line={line}
                editable={Boolean(staff) && campaign.status === "open"}
                onSave={(body) => run(() => api.patchLine(campaign.id, line.id, body), "Строка сохранена.")}
              />
            ))}
          </tbody>
        </table>
        </div>
        {lines.length > limit && (
          <div className="actions">
            <button type="button" className="quiet" onClick={() => setLimit(limit + PAGE)}>
              Показать ещё {Math.min(PAGE, lines.length - limit)} из {lines.length - limit}
            </button>
          </div>
        )}
        {staff && <BatchPrint lines={campaign.lines} onPrinted={() => void reload()} />}
        {staff && (
          <div className="actions">
            {campaign.status === "open" && (
              <button
                className="primary"
                type="button"
                onClick={() => void run(() => api.closeCampaign(campaign.id), "Инвентаризация завершена.")}
              >
                Завершить инвентаризацию
              </button>
            )}
            <button type="button" className="quiet" onClick={() => void download(`/api/campaigns/${campaign.id}/export/opis`, "opis.xlsx")}>
              Опись
            </button>
            <button type="button" className="quiet" onClick={() => void download(`/api/campaigns/${campaign.id}/export/variance`, "slichitelnaya.xlsx")}>
              Сличительная
            </button>
            <button type="button" className="quiet" onClick={() => void download(`/api/campaigns/${campaign.id}/export/order-start`, "prikaz-provedenie.docx")}>
              Приказ о проведении
            </button>
            <button type="button" className="quiet" onClick={() => void download(`/api/campaigns/${campaign.id}/export/order-results`, "prikaz-rezultaty.docx")}>
              Приказ о результатах
            </button>
            <button type="button" className="quiet" onClick={() => void download(`/api/campaigns/${campaign.id}/labels.zip`, "nakleyki.zip")}>
              Наклейки ZIP
            </button>
            {user?.role === "admin" && (
              <button type="button" className="quiet" onClick={() => void download(`/api/campaigns/${campaign.id}/export/1c`, "os-1c.xlsx")}>
                Таблица для 1С
              </button>
            )}
          </div>
        )}
      </section>
    </>
  );
}

function PaperReceipts({
  campaign,
  canMark,
  run,
}: {
  campaign: Campaign;
  canMark: boolean;
  run: (action: () => Promise<unknown>, ok: string) => Promise<void>;
}) {
  const mols = new Map<number, string>();
  for (const line of campaign.lines) {
    if (line.mol_id !== null) mols.set(line.mol_id, line.mol_name || `сотрудник ${line.mol_id}`);
  }
  if (mols.size === 0) return null;
  const signed = new Set(campaign.receipts.map((item) => `${item.user_id}:${item.kind}`));
  return (
    <section className="panel" style={{ marginTop: 14 }}>
      <h2>Расписки МОЛ</h2>
      <p className="msg" style={{ marginTop: 0 }}>
        До начала — о сдаче документов (п. 27), после — о проверке в присутствии МОЛ (п. 31). МОЛ подписывает сам в
        системе или на бумаге; бумажную отмечает председатель.
      </p>
      <table className="data">
        <tbody>
          {[...mols.entries()].map(([id, name]) => (
            <tr key={id}>
              <td>{name}</td>
              {(["documents", "acceptance"] as const).map((kind) => (
                <td key={kind}>
                  {signed.has(`${id}:${kind}`) ? (
                    <span className="msg ok">{kind === "documents" ? "документы: подписано" : "проверка: подписано"}</span>
                  ) : canMark ? (
                    <button type="button" className="quiet" onClick={() => void run(() => api.receipt(campaign.id, kind, id), "Расписка отмечена.")}>
                      {kind === "documents" ? "Документы — подписал на бумаге" : "Проверка — подписал на бумаге"}
                    </button>
                  ) : (
                    <span className="msg">{kind === "documents" ? "документы: нет" : "проверка: нет"}</span>
                  )}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

const PAGE = 100;

const KIND_LABEL: Record<string, string> = {
  found: "на месте",
  partial: "найдено не всё",
  missing: "нет на месте",
  unchecked: "не проверено",
  unaccounted: "сверх перечня",
};

type LineView = "all" | "unchecked" | "found" | "partial" | "missing" | "unaccounted";

function lineKind(line: CampaignLine): Exclude<LineView, "all"> {
  if (line.book_qty === 0 || line.account_kind === "unaccounted") return "unaccounted";
  if (line.actual_qty === null) return "unchecked";
  if (line.actual_qty <= 0 || line.condition === "missing") return "missing";
  if (line.actual_qty < line.book_qty) return "partial";
  return "found";
}

function matchesView(line: CampaignLine, view: LineView): boolean {
  return view === "all" || lineKind(line) === view;
}

function Reconciliation({
  summary,
  view,
  onView,
}: {
  summary: CampaignSummary;
  view: LineView;
  onView: (view: LineView) => void;
}) {
  const checked = summary.total - summary.unchecked;
  const pct = (value: number) => (summary.total ? `${(value / summary.total) * 100}%` : "0%");
  const tiles: { key: LineView; value: number; label: string; tone: string }[] = [
    { key: "all", value: summary.total, label: "в перечне", tone: "" },
    { key: "found", value: summary.found, label: "на месте", tone: "ok" },
    { key: "partial", value: summary.partial, label: "найдено не всё", tone: "warn" },
    { key: "missing", value: summary.missing, label: "нет на месте", tone: "bad" },
    { key: "unchecked", value: summary.unchecked, label: "ещё не проверено", tone: "" },
    { key: "unaccounted", value: summary.unaccounted, label: "нашли сверх перечня", tone: "info" },
  ];
  return (
    <>
      <div className="progress" aria-label={`Проверено ${checked} из ${summary.total}`}>
        <i style={{ width: pct(summary.found), background: "var(--ok)" }} />
        <i style={{ width: pct(summary.partial), background: "var(--warn)" }} />
        <i style={{ width: pct(summary.missing), background: "var(--bad)" }} />
      </div>
      <p className="msg" style={{ marginTop: 0 }}>
        Проверено {checked} из {summary.total}. Нажмите на плашку, чтобы показать только эти строки.
      </p>
      <div className="recon">
        {tiles.map((tile) => (
          <button
            key={tile.key}
            type="button"
            className={`${tile.tone} ${view === tile.key ? "on" : ""}`}
            aria-pressed={view === tile.key}
            onClick={() => onView(view === tile.key ? "all" : tile.key)}
          >
            <b>{tile.value}</b>
            <span>{tile.label}</span>
          </button>
        ))}
      </div>
    </>
  );
}

function LineEditor({
  line,
  editable,
  onSave,
}: {
  line: CampaignLine;
  editable: boolean;
  onSave: (body: Record<string, unknown>) => Promise<void>;
}) {
  const [qty, setQty] = useState(line.actual_qty === null ? "" : String(line.actual_qty));
  const [condition, setCondition] = useState(line.condition || "ok");
  const [qualification, setQualification] = useState(line.qualification || "");
  const [basis, setBasis] = useState(line.valuation_basis || "");
  const [amount, setAmount] = useState(line.valuation_amount || "");
  const [recovery, setRecovery] = useState(line.recovery || "");
  const [open, setOpen] = useState(false);
  const needsJudgement = condition === "damaged" || line.suggested === "shortage" || line.suggested === "surplus" || Boolean(line.qualification);
  const kind = lineKind(line);
  const needsDecision =
    (kind === "missing" || kind === "partial") && !line.recovery
      ? "укажите, на кого отнести стоимость"
      : kind === "unaccounted" && !line.valuation_basis
        ? "нужна оценка"
        : "";

  // Строка формой раскрывается по кнопке: 500 строк по 6 полей тормозят телефон.
  if (!editable || !open) {
    return (
      <tr>
        <td>
          <strong className="mono">{line.new_number || line.old_number || "без номера"}</strong> {line.name}
          <div className="msg" style={{ margin: "2px 0 0" }}>
            {[line.new_number && line.old_number ? `было ${line.old_number}` : "", line.location_name, line.mol_name].filter(Boolean).join(" · ")}
          </div>
        </td>
        <td className="mono">{line.book_qty}</td>
        <td>
          <div className="line-edit">
            <span className={`badge ${kind}`}>{KIND_LABEL[kind]}</span>
            {line.actual_qty !== null && <span className="mono">факт {line.actual_qty}</span>}
            {needsDecision && <span className="msg bad" style={{ margin: 0 }}>{needsDecision}</span>}
            {editable && (
              <button type="button" className="quiet" onClick={() => setOpen(true)}>
                Изменить
              </button>
            )}
          </div>
          {line.residual_value && <div className="msg" style={{ margin: "4px 0 0" }}>остаточная {formatMoney(line.residual_value)}</div>}
        </td>
      </tr>
    );
  }

  return (
    <tr>
      <td>
        <strong>{line.new_number || line.old_number || "без номера"}</strong> {line.name}
        <div>{line.location_name} · {line.mol_name}</div>
        {line.residual_value && <div>остаточная {formatMoney(line.residual_value)}</div>}
      </td>
      <td>{line.book_qty}</td>
      <td>
        <div className="line-edit">
        <input aria-label="Фактическое количество" inputMode="numeric" value={qty} onChange={(event) => setQty(event.target.value)} />
        <select aria-label="Состояние" value={condition} onChange={(event) => setCondition(event.target.value)}>
          {Object.entries(CONDITION_LABEL).map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </select>
        {needsJudgement && (
          <>
            <select aria-label="Квалификация" value={qualification} onChange={(event) => setQualification(event.target.value)}>
              <option value="">Квалификация</option>
              {Object.entries(QUALIFICATION_LABEL).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
            <select aria-label="Основание оценки" value={basis} onChange={(event) => setBasis(event.target.value)}>
              <option value="">Основание оценки</option>
              {Object.entries(VALUATION_LABEL).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
            <input aria-label="Сумма оценки" value={amount} onChange={(event) => setAmount(event.target.value)} placeholder="Сумма" />
            <select aria-label="Куда отнести" value={recovery} onChange={(event) => setRecovery(event.target.value)}>
              <option value="">Куда отнести стоимость</option>
              {Object.entries(RECOVERY_LABEL).map(([value, label]) => (
                <option key={value} value={value}>{label}</option>
              ))}
            </select>
          </>
        )}
        <button
          className="primary"
          type="button"
          onClick={() =>
            void onSave({
              actual_qty: qty === "" ? null : Number(qty),
              condition,
              presence_method: "inspection",
              qualification: qualification || null,
              valuation_basis: basis || null,
              valuation_amount: amount || null,
              recovery: recovery || null,
            })
          }
        >
          Сохранить
        </button>
        <button type="button" className="quiet" onClick={() => setOpen(false)}>
          Отмена
        </button>
        </div>
      </td>
    </tr>
  );
}

// Пачка наклеек для тех, у кого новый номер уже есть, а наклейка ещё ни разу не печаталась.
function BatchPrint({ lines, onPrinted }: { lines: CampaignLine[]; onPrinted: () => void }) {
  const pending = lines.filter((line) => line.new_number && !line.labeled_at);
  if (pending.length === 0) return null;
  const batch = pending.slice(0, 50);
  return (
    <div className="batch-print">
      <p className="hint">
        Номер присвоен, наклейка не печаталась: {pending.length}.
        {pending.length > batch.length ? ` Печатаю по ${batch.length} за раз.` : ""}
      </p>
      <PrintLabels assetIds={batch.map((line) => line.asset_id)} label={`Напечатать ${batch.length}`} onPrinted={onPrinted} />
    </div>
  );
}
