import { createContext, useContext, useEffect, useMemo, useState, type FormEvent } from "react";
import { NavLink, Navigate, Outlet, Route, Routes, useNavigate, useSearchParams } from "react-router-dom";
import { api, type SessionUser } from "./api";
import { ROLE_LABEL } from "./labels";
import { AdminPage } from "./pages/Admin";
import { AssetPage } from "./pages/AssetPage";
import { AssetsPage } from "./pages/Assets";
import { CampaignPage } from "./pages/CampaignPage";
import { CampaignsPage } from "./pages/Campaigns";
import { HelpPage } from "./pages/Help";
import { PublicAssetPage } from "./pages/PublicAsset";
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
        {/* QR с наклейки открывается и без входа: показываем минимум, сотрудника пускаем в карточку. */}
        <Route path="/a/:id" element={<PublicAssetPage />} />
        <Route element={<Guard />}>
          <Route element={<Shell />}>
            <Route index element={<Home />} />
            <Route path="assets" element={<AssetsPage />} />
            <Route path="assets/:id" element={<AssetPage />} />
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
  if (!ready) {
    return (
      <div className="login-stage">
        <p className="msg">Открываю опись…</p>
      </div>
    );
  }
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
    <div className="app-shell">
      <header className="top">
        <a className="brand" href={staff ? "/" : "/assets"}>
          <span className="brand-mark">Опись</span>
          <span className="brand-sub">основные средства</span>
        </a>
        <nav className="top-nav">
          {staff && (
            <NavLink to="/" end>
              Осмотр
            </NavLink>
          )}
          <NavLink to="/assets">Объекты</NavLink>
          <NavLink to="/campaigns">Инвентаризации</NavLink>
          {user.role === "admin" && <NavLink to="/admin">Настройка</NavLink>}
          <NavLink to={staff ? "/help/staff" : "/help"}>Справка</NavLink>
        </nav>
        <div className="top-user">
          <div className="who">
            <strong>{user.full_name}</strong>
            <div>{ROLE_LABEL[user.role]}</div>
          </div>
          <button className="quiet" type="button" onClick={logout}>
            Выйти
          </button>
        </div>
      </header>
      <main className="sheet">
        <Outlet />
      </main>
      <nav className="dock" aria-label="Основные разделы">
        {staff ? (
          <NavLink to="/" end>
            Осмотр
          </NavLink>
        ) : (
          <NavLink to="/assets">Мои</NavLink>
        )}
        <NavLink to="/assets">Объекты</NavLink>
        <NavLink to="/campaigns">Описи</NavLink>
      </nav>
    </div>
  );
}

function LoginPage() {
  const { user, ready, setUser } = useAuth();
  const navigate = useNavigate();
  const [params] = useSearchParams();
  const raw = params.get("next") || "/";
  const next = raw.startsWith("/") && !raw.startsWith("//") ? raw : "/";
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (ready && user) return <Navigate to="/" replace />;

  async function submit(event: FormEvent) {
    event.preventDefault();
    setError("");
    setBusy(true);
    try {
      const signedIn = await api.login(email, password);
      setUser(signedIn);
      navigate(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Не удалось войти");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="login-stage">
      <div className="login-panel">
        <div className="login-brand">Опись</div>
        <h1>Вход в опись</h1>
        <p className="lead">Учёт основных средств учреждения. Почту и пароль выдаёт администратор.</p>
        <form onSubmit={submit}>
          <label className="field">
            Почта
            <input
              value={email}
              onChange={(event) => setEmail(event.target.value)}
              autoComplete="username"
              inputMode="email"
              required
            />
          </label>
          <label className="field">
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
            <button className="primary" type="submit" disabled={busy}>
              {busy ? "Вхожу…" : "Войти"}
            </button>
          </div>
        </form>
      </div>
    </div>
  );
}
