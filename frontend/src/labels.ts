import type { Role } from "./api";

export const ROLE_LABEL: Record<Role, string> = {
  admin: "Администратор",
  commission: "Член комиссии",
  mol: "МОЛ",
};

export const REASON_LABEL: Record<string, string> = {
  annual: "Годовая отчётность",
  transfer: "Передача активов",
  mol_change: "Смена МОЛ",
  brigade: "Коллективная ответственность",
  loss: "Утрата или порча",
  disaster: "Чрезвычайная ситуация",
  reorg: "Реорганизация",
  liquidation: "Ликвидация",
  other: "Решение руководителя",
};

export const CONDITION_LABEL: Record<string, string> = {
  ok: "Исправен",
  repair: "Требует ремонта",
  damaged: "Повреждён",
  missing: "Отсутствует",
};

export const STATUS_LABEL: Record<string, string> = {
  draft: "Черновик",
  open: "Идёт",
  closed: "Завершена",
};

export const QUALIFICATION_LABEL: Record<string, string> = {
  match: "Соответствует учёту",
  surplus: "Излишек",
  shortage: "Недостача",
  damaged_usable: "Испорчен, можно использовать",
  damaged_unusable: "Испорчен, нельзя использовать",
};

export const VALUATION_LABEL: Record<string, string> = {
  fair: "Справедливая стоимость",
  book: "Балансовая стоимость",
  analog: "Балансовая стоимость аналогов",
};

export const RECOVERY_LABEL: Record<string, string> = {
  person: "На виновных или иных лиц",
  expense: "На расходы",
  none: "Возмещать некому",
};

export const ACCOUNT_LABEL: Record<string, string> = {
  balance: "Баланс",
  off_balance: "Забаланс",
  unaccounted: "Не числилось",
};

export function formatMoney(value?: string | null): string {
  if (!value) return "не указана";
  return new Intl.NumberFormat("ru-RU", { style: "currency", currency: "RUB" }).format(Number(value));
}

export function formatStamp(value: string | null | undefined): string {
  if (!value) return "";
  return new Date(value).toLocaleString("ru-RU", {
    timeZone: "Europe/Moscow",
    day: "2-digit",
    month: "2-digit",
    year: "numeric",
    hour: "2-digit",
    minute: "2-digit",
  });
}
