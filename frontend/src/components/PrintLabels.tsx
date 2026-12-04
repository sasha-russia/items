import { useEffect, useState } from "react";
import { bluetoothSupported, connect, isAppleMobile, printLabels, subscribe, type PrinterState } from "../printer";

/**
 * Кнопка печати наклеек на NIIMBOT B1. Где Web Bluetooth нет (iPhone, Firefox, Safari),
 * вместо неё — подсказка и ссылка на PNG для приложения NIIMBOT.
 */
export function PrintLabels({
  assetIds,
  pngHref,
  pngName,
  label = "Печать наклейки",
  onPrinted,
}: {
  assetIds: string[];
  pngHref?: string;
  pngName?: string;
  label?: string;
  onPrinted?: () => void;
}) {
  const [printer, setPrinter] = useState<PrinterState | null>(null);
  const [progress, setProgress] = useState("");
  const [error, setError] = useState("");
  const supported = bluetoothSupported();

  useEffect(() => subscribe(setPrinter), []);

  async function print() {
    setError("");
    setProgress(assetIds.length > 1 ? `0 из ${assetIds.length}` : "Печатаю…");
    try {
      await printLabels(assetIds, {
        onProgress: (done) => setProgress(assetIds.length > 1 ? `${done} из ${assetIds.length}` : "Печатаю…"),
      });
      setProgress(assetIds.length > 1 ? `Напечатано ${assetIds.length}` : "Напечатано");
      onPrinted?.();
    } catch (err) {
      setProgress("");
      setError(err instanceof Error ? err.message : "Печать не удалась");
    }
  }

  const png = pngHref ? (
    <a className="quiet" href={pngHref} download={pngName}>
      Скачать PNG
    </a>
  ) : null;

  if (!supported) {
    return (
      <div className="print-box">
        {png}
        <p className="hint">
          {isAppleMobile()
            ? "На iPhone и iPad браузеры не умеют Bluetooth. Нажмите «Скачать PNG» и напечатайте в приложении NIIMBOT или откройте систему в браузере Bluefy."
            : "Этот браузер не умеет Bluetooth. Для печати на NIIMBOT B1 откройте систему в Chrome или Edge."}
        </p>
      </div>
    );
  }

  const busy = printer?.busy ?? false;
  return (
    <div className="print-box">
      <button className="primary" type="button" disabled={busy || assetIds.length === 0} onClick={() => void print()}>
        {label}
      </button>
      {!printer?.connected && (
        <button className="quiet" type="button" disabled={busy} onClick={() => void connect().catch(() => undefined)}>
          Подключить принтер
        </button>
      )}
      {png}
      <span className="hint" aria-live="polite">
        {error || progress || (printer?.connected ? `Принтер ${printer.model} подключён` : "Принтер не подключён")}
      </span>
    </div>
  );
}
