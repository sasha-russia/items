export type Role = "admin" | "commission" | "mol";

export type SessionUser = {
  id: number;
  full_name: string;
  email: string;
  role: Role;
  active: boolean;
};

export type Category = {
  id: number;
  code: string;
  name: string;
  pad: number;
  next_seq: number;
  next_number: string;
  active: boolean;
};

export type Place = { id: number; name: string };

export type Org = {
  name: string;
  inn: string | null;
  director_title: string;
  director_name: string;
  city: string;
};

export type Asset = {
  id: string;
  old_number: string | null;
  new_number: string | null;
  name: string;
  category_id: number | null;
  category_code: string | null;
  category_name: string | null;
  location_id: number | null;
  location_name: string | null;
  mol_id: number | null;
  mol_name: string | null;
  condition: string | null;
  retired: boolean;
  note: string | null;
  account_kind: string;
  quantity?: number;
  match?: string;
  labeled_at?: string | null;
  photos: { id: number }[];
  account_code?: string | null;
  initial_cost?: string | null;
  book_value?: string | null;
  residual_value?: string | null;
  acquired_on?: string | null;
};

export type CampaignBrief = {
  id: number;
  title: string;
  reason: string;
  as_of_date: string;
  start_date: string;
  end_date: string;
  status: string;
  location_id: number | null;
  location_name: string | null;
  order_number: string | null;
  order_date: string | null;
  head_name: string;
  head_approved_on: string | null;
};

export type CampaignLine = {
  id: number;
  asset_id: string;
  name: string;
  old_number: string | null;
  new_number: string | null;
  labeled_at?: string | null;
  location_name: string | null;
  mol_id: number | null;
  mol_name: string | null;
  account_kind: string;
  book_qty: number;
  actual_qty: number | null;
  condition: string | null;
  presence_method: string | null;
  comment: string | null;
  qualification: string | null;
  suggested: string | null;
  valuation_basis: string | null;
  recovery: string | null;
  residual_value?: string | null;
  valuation_amount?: string | null;
};

export type CampaignSummary = {
  total: number;
  found: number;
  missing: number;
  partial: number;
  unchecked: number;
  surplus: number;
  unaccounted: number;
};

export type ImportReport = {
  created: number;
  updated: number;
  rows: number;
  pieces: number;
  without_number: number;
  users: { full_name: string; email: string; password: string }[];
  warnings: string[];
  warnings_total: number;
  dry_run?: boolean;
  new_mols?: string[];
};

export type PublicAsset = {
  id: string;
  new_number: string | null;
  name: string;
  category_name: string | null;
  retired: boolean;
  labeled_at: string | null;
  organization: string | null;
};

export type Campaign = CampaignBrief & {
  summary?: CampaignSummary;
  members: { user_id: number; full_name: string; is_chair: boolean; present: boolean }[];
  lines: CampaignLine[];
  receipts: { user_id: number; kind: string; signed_at: string }[];
  problems: string[];
};

export class ApiError extends Error {
  items: string[];

  constructor(message: string, items: string[] = []) {
    super(message);
    this.items = items.length ? items : [message];
  }
}

// Справочники меняются редко, а запрашивались на каждом экране. Держим их минуту
// и сбрасываем после любого изменения данных.
const CACHED = new Set(["/api/categories", "/api/locations", "/api/users"]);
const cache = new Map<string, { at: number; value: Promise<unknown> }>();
const CACHE_MS = 60_000;

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = (init.method || "GET").toUpperCase();
  if (method !== "GET") {
    cache.clear();
    return send<T>(path, init);
  }
  if (!CACHED.has(path)) return send<T>(path, init);
  const hit = cache.get(path);
  if (hit && Date.now() - hit.at < CACHE_MS) return hit.value as Promise<T>;
  const value = send<T>(path, init);
  cache.set(path, { at: Date.now(), value });
  value.catch(() => cache.delete(path));
  return value;
}

async function send<T>(path: string, init: RequestInit = {}): Promise<T> {
  const headers = new Headers(init.headers);
  if (init.body && !(init.body instanceof FormData) && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const response = await fetch(path, { ...init, headers, credentials: "include" });
  const text = await response.text();
  const data = text ? JSON.parse(text) : null;
  if (!response.ok) {
    const detail = data?.detail;
    if (detail && typeof detail === "object" && Array.isArray(detail.problems)) {
      throw new ApiError(detail.problems.join("\n"), detail.problems);
    }
    if (detail && typeof detail === "object" && Array.isArray(detail.errors)) {
      throw new ApiError(detail.errors.join("\n"), detail.errors);
    }
    throw new ApiError(typeof detail === "string" ? detail : "Не получилось выполнить запрос");
  }
  return data as T;
}

export const api = {
  me: () => request<SessionUser>("/api/auth/me"),
  login: (email: string, password: string) =>
    request<SessionUser>("/api/auth/login", { method: "POST", body: JSON.stringify({ email, password }) }),
  logout: () => request<{ ok: boolean }>("/api/auth/logout", { method: "POST" }),
  org: () => request<Org>("/api/org"),
  saveOrg: (body: Org) => request<Org>("/api/org", { method: "PUT", body: JSON.stringify(body) }),
  categories: () => request<Category[]>("/api/categories"),
  saveCategory: (id: number, body: Partial<Category>) =>
    request<Category>(`/api/categories/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  locations: () => request<Place[]>("/api/locations"),
  createLocation: (name: string) =>
    request<Place>("/api/locations", { method: "POST", body: JSON.stringify({ name }) }),
  users: () => request<SessionUser[]>("/api/users"),
  createUser: (body: { full_name: string; email: string; password: string; role: Role }) =>
    request<SessionUser>("/api/users", { method: "POST", body: JSON.stringify(body) }),
  patchUser: (id: number, body: Record<string, unknown>) =>
    request<SessionUser>(`/api/users/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  importFile: (file: File, dryRun = false, defaults: { molId?: string; location?: string } = {}) => {
    const body = new FormData();
    body.append("file", file);
    const query = new URLSearchParams();
    if (dryRun) query.set("dry_run", "true");
    if (defaults.molId) query.set("default_mol_id", defaults.molId);
    if (defaults.location?.trim()) query.set("default_location", defaults.location.trim());
    const qs = query.toString();
    return request<ImportReport>(
      qs ? `/api/import?${qs}` : "/api/import",
      { method: "POST", body },
    );
  },
  assets: (query: string) => request<{ total: number; items: Asset[] }>(`/api/assets${query}`),
  publicAsset: (id: string) => request<PublicAsset>(`/api/public/assets/${id}`),
  asset: (id: string) => request<Asset>(`/api/assets/${id}`),
  createAsset: (body: Record<string, unknown>) =>
    request<Asset>("/api/assets", { method: "POST", body: JSON.stringify(body) }),
  patchAsset: (id: string, body: Record<string, unknown>) =>
    request<Asset>(`/api/assets/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  scan: (code: string) => request<{ code: string; items: Asset[]; fuzzy?: boolean }>("/api/assets/scan", { method: "POST", body: JSON.stringify({ code }) }),
  assign: (id: string, categoryId?: number) =>
    request<Asset>(`/api/assets/${id}/assign`, {
      method: "POST",
      body: JSON.stringify(categoryId ? { category_id: categoryId } : {}),
    }),
  uploadPhoto: (id: string, file: File) => {
    const body = new FormData();
    body.append("file", file);
    return request<{ id: number }>(`/api/assets/${id}/photos`, { method: "POST", body });
  },
  campaigns: () => request<CampaignBrief[]>("/api/campaigns"),
  currentCampaign: () => request<CampaignBrief | null>("/api/campaigns/current"),
  campaign: (id: number) => request<Campaign>(`/api/campaigns/${id}`),
  createCampaign: (body: Record<string, unknown>) =>
    request<Campaign>("/api/campaigns", { method: "POST", body: JSON.stringify(body) }),
  patchCampaign: (id: number, body: Record<string, unknown>) =>
    request<Campaign>(`/api/campaigns/${id}`, { method: "PATCH", body: JSON.stringify(body) }),
  addMember: (id: number, userId: number, isChair: boolean) =>
    request<Campaign>(`/api/campaigns/${id}/members`, {
      method: "POST",
      body: JSON.stringify({ user_id: userId, is_chair: isChair }),
    }),
  markPresence: (id: number, userId: number, present: boolean) =>
    request<Campaign>(`/api/campaigns/${id}/members/${userId}`, {
      method: "PATCH",
      body: JSON.stringify({ present }),
    }),
  openCampaign: (id: number) => request<Campaign>(`/api/campaigns/${id}/open`, { method: "POST" }),
  markLine: (campaignId: number, assetId: string, body: Record<string, unknown>) =>
    request<CampaignLine>(`/api/campaigns/${campaignId}/lines/by-asset/${assetId}`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  patchLine: (campaignId: number, lineId: number, body: Record<string, unknown>) =>
    request<CampaignLine>(`/api/campaigns/${campaignId}/lines/${lineId}`, {
      method: "PATCH",
      body: JSON.stringify(body),
    }),
  unaccounted: (campaignId: number, body: Record<string, unknown>) =>
    request<{ asset_id: string }>(`/api/campaigns/${campaignId}/unaccounted`, {
      method: "POST",
      body: JSON.stringify(body),
    }),
  markMissing: (campaignId: number, recovery: string | null) =>
    request<{ marked: number; skipped_own: number }>(`/api/campaigns/${campaignId}/lines/mark-missing`, {
      method: "POST",
      body: JSON.stringify({ recovery }),
    }),
  receipt: (campaignId: number, kind: "documents" | "acceptance", userId?: number) =>
    request<Campaign>(`/api/campaigns/${campaignId}/receipts`, {
      method: "POST",
      body: JSON.stringify({ kind, user_id: userId ?? null }),
    }),
  closeCampaign: (id: number) => request<Campaign>(`/api/campaigns/${id}/close`, { method: "POST" }),
};

export async function download(path: string, filename: string): Promise<void> {
  const response = await fetch(path, { credentials: "include" });
  if (!response.ok) {
    const data = await response.json().catch(() => ({}));
    const detail = data?.detail;
    throw new ApiError(typeof detail === "string" ? detail : "Не удалось скачать файл");
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}
