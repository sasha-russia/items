// Печать термонаклеек на NIIMBOT B1 по Bluetooth прямо из браузера.
// Протокол — открытая библиотека @mmote/niimbluelib (MIT), на ней работает NiimBlue.
//
// Web Bluetooth есть в Chrome/Edge/Opera/Samsung Internet на Android, Windows, macOS, ChromeOS.
// На iPhone и iPad его нет ни в одном браузере (все они на WebKit). Там печатаем PNG
// через приложение NIIMBOT или открываем систему в браузере Bluefy, где Web Bluetooth есть.
// Библиотека грузится только при первом подключении: первая загрузка страницы на телефоне остаётся лёгкой.
import type { NiimbotBluetoothClient, PrintTaskName } from "@mmote/niimbluelib";

const lib = () => import("@mmote/niimbluelib");

// Размер наклейки 48×30 мм при 203 dpi; ширина равна печатающей головке B1 (384 точки).
const LABEL_W = 384;
const LABEL_H = 240;

type Listener = (state: PrinterState) => void;
export type PrinterState = { connected: boolean; model: string | null; busy: boolean; error: string };

let client: NiimbotBluetoothClient | null = null;
let state: PrinterState = { connected: false, model: null, busy: false, error: "" };
const listeners = new Set<Listener>();

function emit(patch: Partial<PrinterState>) {
  state = { ...state, ...patch };
  listeners.forEach((listener) => listener(state));
}

export function subscribe(listener: Listener): () => void {
  listeners.add(listener);
  listener(state);
  return () => listeners.delete(listener);
}

export function bluetoothSupported(): boolean {
  return typeof navigator !== "undefined" && "bluetooth" in navigator;
}

export function isAppleMobile(): boolean {
  return /iPhone|iPad|iPod/.test(navigator.userAgent) || (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
}

/** Вызывать только из обработчика нажатия: браузер покажет выбор устройства. */
export async function connect(): Promise<void> {
  if (!bluetoothSupported()) throw new Error("Этот браузер не умеет Bluetooth. Нужен Chrome на Android или компьютере.");
  if (client?.isConnected()) return;
  emit({ busy: true, error: "" });
  try {
    const { NiimbotBluetoothClient: Client } = await lib();
    client = new Client();
    client.on("disconnect", () => emit({ connected: false, model: null }));
    await client.connect();
    const meta = client.getModelMetadata();
    emit({ connected: true, model: meta?.model ?? "NIIMBOT" });
  } catch (err) {
    client = null;
    emit({ error: describe(err) });
    throw err;
  } finally {
    emit({ busy: false });
  }
}

export async function disconnect(): Promise<void> {
  await client?.disconnect();
  client = null;
  emit({ connected: false, model: null });
}

async function labelCanvas(assetId: string): Promise<HTMLCanvasElement> {
  // Тот же PNG, что и для скачивания: так наклейка из браузера и из приложения NIIMBOT одинакова.
  const response = await fetch(`/api/assets/${assetId}/label.png`, { credentials: "include" });
  if (!response.ok) {
    const text = await response.text();
    let detail = "Не удалось подготовить наклейку";
    try {
      detail = JSON.parse(text).detail || detail;
    } catch {
      /* not json */
    }
    throw new Error(detail);
  }
  const bitmap = await createImageBitmap(await response.blob());
  const canvas = document.createElement("canvas");
  canvas.width = LABEL_W;
  canvas.height = LABEL_H;
  const ctx = canvas.getContext("2d");
  if (!ctx) throw new Error("Браузер не дал нарисовать наклейку");
  ctx.fillStyle = "#fff";
  ctx.fillRect(0, 0, LABEL_W, LABEL_H);
  ctx.drawImage(bitmap, 0, 0, LABEL_W, LABEL_H);
  return canvas;
}

/**
 * Печатает наклейки по очереди. Первая печать фиксирует дату постановки на учёт на сервере.
 * onProgress(n) вызывается после каждой напечатанной наклейки.
 */
export async function printLabels(
  assetIds: string[],
  options: { density?: number; onProgress?: (done: number) => void } = {},
): Promise<void> {
  if (!client?.isConnected()) await connect();
  const active = client;
  if (!active) throw new Error("Принтер не подключён");
  emit({ busy: true, error: "" });
  try {
    const { ImageEncoder, LabelType, PageColorType } = await lib();
    const taskName: PrintTaskName = active.getPrintTaskType() ?? "B1";
    const task = active.protocol.newPrintTask(taskName, {
      totalPages: assetIds.length,
      density: options.density ?? 3,
      labelType: LabelType.WithGaps,
    });
    // Картинки готовим до начала печати: пока принтер ждёт данные, он может сбросить задание.
    const pages = [];
    for (const id of assetIds) {
      pages.push(ImageEncoder.encodeCanvas(await labelCanvas(id), PageColorType.SingleColor, "top"));
    }
    await task.printInit();
    for (let index = 0; index < pages.length; index += 1) {
      await task.printPage(pages[index], 1);
      await task.waitForPageFinished();
      options.onProgress?.(index + 1);
    }
    await task.waitForFinished();
  } catch (err) {
    emit({ error: describe(err) });
    throw new Error(describe(err));
  } finally {
    try {
      await active.protocol.printEnd();
    } catch {
      /* принтер мог уже отключиться */
    }
    emit({ busy: false });
  }
}

function describe(err: unknown): string {
  const text = err instanceof Error ? err.message : String(err);
  if (/User cancelled|chooser/i.test(text)) return "Выбор принтера отменён.";
  if (/GATT|disconnected|NetworkError/i.test(text)) return "Связь с принтером прервалась. Включите принтер и подключитесь снова.";
  if (/timeout/i.test(text)) return "Принтер не ответил. Проверьте рулон наклеек и крышку.";
  return text;
}
