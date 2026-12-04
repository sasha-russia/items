/// <reference types="vite/client" />

interface BarcodeDetector {
  detect(source: CanvasImageSource): Promise<Array<{ rawValue?: string }>>;
}

interface Window {
  BarcodeDetector?: {
    new (options?: { formats?: string[] }): BarcodeDetector;
  };
}
