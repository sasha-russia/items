import { useEffect, useState } from "react";
import { Link, Navigate, useParams } from "react-router-dom";
import { api, type PublicAsset } from "../api";
import { useAuth } from "../App";
import { formatStamp } from "../labels";

export function PublicAssetPage() {
  const { id = "" } = useParams();
  const { user, ready } = useAuth();
  const [asset, setAsset] = useState<PublicAsset | null>(null);
  const [error, setError] = useState("");

  useEffect(() => {
    if (!ready || user) return;
    api
      .publicAsset(id)
      .then(setAsset)
      .catch((err: unknown) => setError(err instanceof Error ? err.message : "Объект не найден"));
  }, [id, ready, user]);

  if (!ready) return <div className="login-stage"><p className="msg">Открываю…</p></div>;
  if (user) return <Navigate to={`/assets/${id}`} replace />;

  return (
    <div className="login-stage">
      <div className="login-panel">
        {error && <p className="msg bad">{error}</p>}
        {!asset && !error && <p className="msg">Загружаю…</p>}
        {asset && (
          <>
            <p className="login-brand">{asset.organization || "Инвентарный объект"}</p>
            <div className="tag" style={{ margin: "10px 0 14px" }}>
              <div>
                <div className="num">{asset.new_number || "номер не присвоен"}</div>
                <div className="name">{asset.name}</div>
              </div>
              <div className="meta">
                <div>{asset.category_name || "без категории"}</div>
                {asset.labeled_at && <div>на учёте с {formatStamp(asset.labeled_at)}</div>}
                {asset.retired && <div>списан</div>}
              </div>
            </div>
            <p className="lead">Это имущество учреждения. Подробности доступны сотрудникам после входа.</p>
          </>
        )}
        <Link className="btn primary" style={{ display: "inline-flex", alignItems: "center", textDecoration: "none" }} to={`/login?next=${encodeURIComponent(`/assets/${id}`)}`}>
          Войти как сотрудник
        </Link>
      </div>
    </div>
  );
}
