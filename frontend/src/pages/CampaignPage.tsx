import { useEffect, useState } from "react";
import { useParams } from "react-router-dom";
import { ApiError, api, download, type Campaign, type CampaignLine, type SessionUser } from "../api";
import { useAuth } from "../App";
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
  const [onlyOpen, setOnlyOpen] = useState(false);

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
  const lines = onlyOpen ? campaign.lines.filter((line) => line.actual_qty === null) : campaign.lines;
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
        <h2>Опись</h2>
        <label className="field" style={{ maxWidth: 280 }}>
          <span style={{ display: "flex", gap: 8, alignItems: "center", fontWeight: 500 }}>
            <input type="checkbox" checked={onlyOpen} onChange={(event) => setOnlyOpen(event.target.checked)} />
            только без отметки
          </span>
        </label>
        <table className="data lines">
          <thead>
            <tr>
              <th>Объект</th>
              <th>Учёт</th>
              <th>Факт</th>
            </tr>
          </thead>
          <tbody>
            {lines.map((line) => (
              <LineEditor
                key={line.id}
                line={line}
                editable={Boolean(staff) && campaign.status === "open"}
                onSave={(body) => run(() => api.patchLine(campaign.id, line.id, body), "Строка сохранена.")}
              />
            ))}
          </tbody>
        </table>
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
  const needsJudgement = condition === "damaged" || line.suggested === "shortage" || line.suggested === "surplus" || Boolean(line.qualification);

  if (!editable) {
    return (
      <tr>
        <td>
          <strong>{line.new_number || line.old_number || "без номера"}</strong> {line.name}
          <div>{line.mol_name}</div>
        </td>
        <td>{line.book_qty}</td>
        <td>
          {line.actual_qty ?? "—"} {line.condition ? CONDITION_LABEL[line.condition] : ""}
          {line.residual_value && <div>остаточная {formatMoney(line.residual_value)}</div>}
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
        <input aria-label="Фактическое количество" value={qty} onChange={(event) => setQty(event.target.value)} />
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
          Сохранить строку
        </button>
      </td>
    </tr>
  );
}
