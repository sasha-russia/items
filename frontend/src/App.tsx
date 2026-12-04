import { createContext, useContext, useEffect, useMemo, useState, type FormEvent } from "react";
import { NavLink, Navigate, Outlet, Route, Routes, useNavigate } from "react-router-dom";
import { api, type SessionUser } from "./api";
import { ROLE_LABEL } from "./labels";
import { AdminPage } from "./pages/Admin";
import { AssetPage } from "./pages/AssetPage";
import { AssetsPage } from "./pages/Assets";
import { CampaignPage } from "./pages/CampaignPage";
import { CampaignsPage } from "./pages/Campaigns";
import { HelpPage } from "./pages/Help";
import { ScanPage } from "./pages/Scan";

type AuthValue = {
  user: SessionUser | null;
  ready: boolean;
  setUser: (user: SessionUser | null) => void;
};

const AuthContext = createContext<AuthValue | null>(null);

export function useAuth(): AuthValue {
  const value = useContext(AuthContext);
  if (!value) throw new Error("Нет контекста входа");
  return value;
}

export function App() {
  const [user, setUser] = useState<SessionUser | null>(null);
  const [ready, setReady] = useState(false);
  const value = useMemo(() => ({ user, ready, setUser }), [user, ready]);

  useEffect(() => {
    api.me().then(setUser).catch(() => setUser(null)).finally(() => setReady(true));
  }, []);

  return (
    <AuthContext.Provider value={value}>
      <Routes>
        <Route path="/login" element={<LoginPage />} />
        <Route element={<Guard />}>
          <Route element={<Shell />}>
            <Route index element={<Home />} />
            <Route path="assets" element={<AssetsPage />} />
            <Route path="assets/:id" element={<AssetPage />} />
            <Route path="a/:id" element={<AssetPage />} />
            <Route path="campaigns" element={<CampaignsPage />} />
            <Route path="campaigns/:id" element={<CampaignPage />} />
            <Route path="admin" element={<AdminPage />} />
            <Route path="help" element={<HelpPage staff={false} />} />
            <Route path="help/staff" element={<HelpPage staff />} />
          </Route>
        </Route>
      </Routes>
    </AuthContext.Provider>
  );
}

function Guard() {
  const { user, ready } = useAuth();
  if (!ready) return <p className="sheet">Открываю опись…</p>;
  if (!user) return <Navigate to="/login" replace />;
  return <Outlet />;
}

function Home() {
  const { user } = useAuth();
  if (user?.role === "mol") return <Navigate to="/assets" replace />;
  return <ScanPage />;
}

function Shell() {
  const { user, setUser } = useAuth();
  const navigate = useNavigate();
  if (!user) return null;
  const staff = user.role !== "mol";

  async function logout() {
    await api.logout();
    setUser(null);
    navigate("/login");
  }

  return (
    <>
      <header className="top">
        <a className="brand" href="/">
          <span className="brand-mark">Опись</span>
          <span className="brand-sub">основные средства</span>
        </a>
        <nav>
          {staff && (
            <NavLink to="/" end>
              Осмотр
            </NavLink>
          )}
          <NavLink to="/assets">Объекты</NavLink>
          <NavLink to="/campaigns">Инвентаризации</NavLink>
          {user.role === "admin" && <NavLink to="/admin">Настройка</NavLink>}
          <NavLink to="/help">Справка</NavLink>
          {staff && <NavLink to="/help/staff">Для комиссии</NavLink>}
        </nav>
        <div className="who">
          <strong>{user.full_name}</strong>
          <div>{ROLE_LABEL[user.role]}</div>
        </div>
        <button className="quiet" type="button" onClick={logout}>
          Выйти
        </button>
      </header>
      <main className="sheet">
        <Outlet />
      </main>
    </>
  );
}

function LoginPage() {
  const { user, ready, setUser } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");

  if (ready && user) return <Navigate to="/" replace />;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    try {
      const next = await api.login(email, password);
      setUser(next);
      navigate("/");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось войти");
    }
  }

  return (
    <main className="sheet">
      <h1>Вход в опись</h1>
      <p className="lead">Основные средства учреждения. Войдите почтой, которую выдал администратор.</p>
      <form onSubmit={submit}>
        <label className="row">
          Почта
          <input value={email} onChange={(event) => setEmail(event.target.value)} autoComplete="username" required />
        </label>
        <label className="row">
          Пароль
          <input
            type="password"
            value={password}
            onChange={(event) => setPassword(event.target.value)}
            autoComplete="current-password"
            required
          />
        </label>
        {error && <p className="msg bad">{error}</p>}
        <div className="actions">
          <button type="submit">Войти</button>
        </div>
      </form>
    </main>
  );
}
