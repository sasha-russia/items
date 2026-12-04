import { useEffect, useState } from "react";
import { api, type Category, type ImportReport, type Org, type Role, type SessionUser } from "../api";
import { ROLE_LABEL } from "../labels";

export function AdminPage() {
  const [org, setOrg] = useState<Org | null>(null);
  const [categories, setCategories] = useState<Category[]>([]);
  const [users, setUsers] = useState<SessionUser[]>([]);
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  const [importFile, setImportFile] = useState<File | null>(null);
  const [preview, setPreview] = useState<ImportReport | null>(null);
  const [defaultMol, setDefaultMol] = useState("");
  const [defaultPlace, setDefaultPlace] = useState("");
  const [passwords, setPasswords] = useState<{ full_name: string; email: string; password: string }[]>([]);

  async function reload() {
    const [nextOrg, nextCategories, nextUsers] = await Promise.all([api.org(), api.categories(), api.users()]);
    setOrg(nextOrg);
    setCategories(nextCategories);
    setUsers(nextUsers);
  }

  useEffect(() => {
    reload().catch((err: unknown) => setError(err instanceof Error ? err.message : "Не удалось загрузить настройку"));
  }, []);

  async function run(action: () => Promise<unknown>, ok: string) {
    setError("");
    setMessage("");
    try {
      await action();
      await reload();
      setMessage(ok);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось сохранить");
    }
  }

  // Пока данные не пришли, страницу не рисуем по частям: иначе блоки появляются по очереди и экран прыгает.
  if (!org) {
    return (
      <>
        <h1>Настройка</h1>
        {error ? <p className="msg bad">{error}</p> : <p className="lead">Загружаю…</p>}
      </>
    );
  }

  return (
    <>
      <h1>Настройка</h1>
      {message && <p className="msg ok">{message}</p>}
      {error && <p className="msg bad">{error}</p>}
      <p className="lead">Учреждение, категории номеров, сотрудники и импорт исходного перечня.</p>
      {org && (
        <form
          className="panel"
          onSubmit={(event) => {
            event.preventDefault();
            void run(() => api.saveOrg(org), "Учреждение сохранено.");
          }}
        >
          <h2>Учреждение</h2>
          <label className="field">Название<input value={org.name} onChange={(event) => setOrg({ ...org, name: event.target.value })} /></label>
          <label className="field">ИНН<input value={org.inn || ""} onChange={(event) => setOrg({ ...org, inn: event.target.value })} /></label>
          <label className="field">Город<input value={org.city} onChange={(event) => setOrg({ ...org, city: event.target.value })} /></label>
          <label className="field">Должность руководителя<input value={org.director_title} onChange={(event) => setOrg({ ...org, director_title: event.target.value })} /></label>
          <label className="field">ФИО руководителя<input value={org.director_name} onChange={(event) => setOrg({ ...org, director_name: event.target.value })} /></label>
          <button className="primary" type="submit">Сохранить учреждение</button>
        </form>
      )}
      <section className="panel" style={{ marginTop: 14 }}>
      <h2>Категории номеров</h2>
      <p className="lead">Код печатается на наклейке и не меняется. Название можно поправить, если рабочее имя не то.</p>
      <table className="data">
        <thead>
          <tr>
            <th>Код</th>
            <th>Название</th>
            <th>Следующий номер</th>
          </tr>
        </thead>
        <tbody>
          {categories.map((category) => (
            <tr key={category.id}>
              <td>{category.code}</td>
              <td>
                <input
                  aria-label={`Название ${category.code}`}
                  defaultValue={category.name}
                  onBlur={(event) => {
                    if (event.target.value !== category.name) {
                      void run(() => api.saveCategory(category.id, { name: event.target.value }), "Категория сохранена.");
                    }
                  }}
                />
              </td>
              <td>{category.next_number}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </section>
      <section className="panel" style={{ marginTop: 14 }}>
      <h2>Сотрудники</h2>
      <UserForm onCreate={(body) => run(() => api.createUser(body), "Сотрудник добавлен.")} />
      <table className="data">
        <tbody>
          {users.map((person) => (
            <tr key={person.id}>
              <td>{person.full_name}</td>
              <td>{person.email}</td>
              <td>{ROLE_LABEL[person.role]}</td>
              <td>{person.active ? "активен" : "отключён"}</td>
            </tr>
          ))}
        </tbody>
      </table>
      </section>
      <section className="panel" style={{ marginTop: 14 }}>
      <h2>Загрузка перечня имущества</h2>
      <p className="lead">
        Файл XLSX или CSV — например, перечень передаваемого имущества или ведомость из 1С. Шапку отчёта над таблицей
        можно оставить: строка заголовков найдётся сама. Узнаваемые колонки: инвентарный номер, наименование,
        количество, местонахождение, МОЛ, категория, стоимость, дата принятия, счёт. Повторная загрузка обновляет
        объекты с тем же инвентарным номером. Сначала файл проверяется, и в базу ничего не пишется.
      </p>
      <div className="actions" style={{ marginTop: 0, alignItems: "end" }}>
        <label className="field" style={{ minWidth: 240 }}>
          МОЛ для строк без МОЛ
          <select value={defaultMol} onChange={(event) => { setDefaultMol(event.target.value); setPreview(null); setImportFile(null); }}>
            <option value="">не назначать</option>
            {users.filter((person) => person.role === "mol" && person.active).map((person) => (
              <option key={person.id} value={person.id}>{person.full_name}</option>
            ))}
          </select>
        </label>
        <label className="field" style={{ minWidth: 240 }}>
          Место для строк без места
          <input value={defaultPlace} placeholder="например, Пресс-служба" onChange={(event) => { setDefaultPlace(event.target.value); setPreview(null); setImportFile(null); }} />
        </label>
      </div>
      <input
        type="file"
        accept=".csv,.xlsx"
        key={importFile ? importFile.name : "empty"}
        onChange={(event) => {
          const file = event.target.files?.[0] || null;
          setImportFile(file);
          setPreview(null);
          setError("");
          setMessage("");
          if (!file) return;
          api
            .importFile(file, true, { molId: defaultMol, location: defaultPlace })
            .then(setPreview)
            .catch((err: unknown) => setError(err instanceof Error ? err.message : "Файл не прошёл проверку"));
        }}
      />
      {error && <p className="msg bad" style={{ whiteSpace: "pre-line" }}>{error}</p>}
      {message && <p className="msg ok">{message}</p>}
      {preview && importFile && (
        <div className="import-report">
          <strong>Проверка файла «{importFile.name}»: ошибок нет</strong>
          <dl>
            <dt>Строк с объектами</dt><dd>{preview.rows}</dd>
            <dt>Всего штук</dt><dd>{preview.pieces}</dd>
            <dt>Будет добавлено</dt><dd>{preview.created}</dd>
            <dt>Будет обновлено</dt><dd>{preview.updated}</dd>
            <dt>Без инвентарного номера</dt><dd>{preview.without_number}</dd>
            {preview.new_mols && preview.new_mols.length > 0 && (
              <>
                <dt>Новые МОЛ</dt><dd>{preview.new_mols.join(", ")}</dd>
              </>
            )}
          </dl>
          {preview.warnings.length > 0 && (
            <>
              <p className="msg">Замечания ({preview.warnings_total}):</p>
              <ul>
                {preview.warnings.map((item) => (
                  <li key={item}>{item}</li>
                ))}
              </ul>
            </>
          )}
          <div className="actions">
            <button
              className="primary"
              type="button"
              onClick={() =>
                api
                  .importFile(importFile, false, { molId: defaultMol, location: defaultPlace })
                  .then(async (report) => {
                    setPasswords(report.users);
                    setPreview(null);
                    setImportFile(null);
                    await reload();
                    setMessage(`Загружено: добавлено ${report.created}, обновлено ${report.updated}, всего штук ${report.pieces}.`);
                  })
                  .catch((err: unknown) => setError(err instanceof Error ? err.message : "Загрузка не прошла"))
              }
            >
              Загрузить в базу
            </button>
            <button className="quiet" type="button" onClick={() => { setPreview(null); setImportFile(null); }}>
              Отмена
            </button>
          </div>
        </div>
      )}
      {passwords.length > 0 && (
        <>
          <p>Пароли новых МОЛ показываются один раз. Передайте их и попросите сменить.</p>
          <ul>
            {passwords.map((item) => (
              <li key={item.email}>
                {item.full_name}: {item.email} — {item.password}
              </li>
            ))}
          </ul>
        </>
      )}
      </section>
    </>
  );
}

function UserForm({ onCreate }: { onCreate: (body: { full_name: string; email: string; password: string; role: Role }) => Promise<void> }) {
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [role, setRole] = useState<Role>("mol");

  return (
    <form
      onSubmit={(event) => {
        event.preventDefault();
        void onCreate({ full_name: fullName, email, password, role }).then(() => {
          setFullName("");
          setEmail("");
          setPassword("");
        });
      }}
    >
      <label className="field">ФИО<input value={fullName} onChange={(event) => setFullName(event.target.value)} required /></label>
      <label className="field">Почта<input value={email} onChange={(event) => setEmail(event.target.value)} required /></label>
      <label className="field">Пароль<input value={password} onChange={(event) => setPassword(event.target.value)} required minLength={8} /></label>
      <label className="field">
        Роль
        <select value={role} onChange={(event) => setRole(event.target.value as Role)}>
          {Object.entries(ROLE_LABEL).map(([value, label]) => (
            <option key={value} value={value}>{label}</option>
          ))}
        </select>
      </label>
      <button className="primary" type="submit">Добавить сотрудника</button>
    </form>
  );
}
