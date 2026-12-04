import type {
  LoadPairResponse,
  RetargetConfigInput,
  RetargetResponse,
  RuntimeStatus,
  SolverStageId,
} from "../types/boneSnap";

export interface InitialPairPayload {
  hasCustomInitial: boolean;
  sourceName?: string;
  targetName?: string;
  sourceBuffer?: ArrayBuffer;
  targetBuffer?: ArrayBuffer;
}

function decodeBase64ToArrayBuffer(b64: string): ArrayBuffer {
  const binStr = atob(b64);
  const bytes = new Uint8Array(binStr.length);
  for (let i = 0; i < binStr.length; i++) {
    bytes[i] = binStr.charCodeAt(i);
  }
  return bytes.buffer;
}

export class EngineClient {
  private backend: "pyodide" | "local-server" = "pyodide";
  private worker: Worker | null = null;
  private status: RuntimeStatus = {
    backend: "pyodide",
    ready: false,
    detail: "Loading Python...",
  };
  private listeners = new Set<(s: RuntimeStatus) => void>();
  private backendPromise: Promise<"pyodide" | "local-server"> | null = null;
  private initPromise: Promise<void> | null = null;
  private reqSeq = 0;
  private activeCancelRejects = new Set<() => void>();

  constructor(options?: { lazy?: boolean }) {
    if (!options?.lazy) {
      this.startRuntime();
    }
  }

  /** Trigger runtime detection & WASM worker pre-warming idempotently. */
  startRuntime(): Promise<void> {
    if (this.initPromise) return this.initPromise;
    let resolveBackend!: (b: "pyodide" | "local-server") => void;
    this.backendPromise = new Promise((r) => {
      resolveBackend = r;
    });
    this.initPromise = this.detectAndInit(resolveBackend);
    return this.initPromise;
  }

  subscribeStatus(cb: (s: RuntimeStatus) => void): () => void {
    this.listeners.add(cb);
    cb(this.status);
    return () => this.listeners.delete(cb);
  }

  private setStatus(next: RuntimeStatus): void {
    this.status = next;
    for (const cb of this.listeners) cb(next);
  }

  private async detectAndInit(
    resolveBackend: (b: "pyodide" | "local-server") => void
  ): Promise<void> {
    this.setStatus({
      backend: "pyodide",
      ready: false,
      detail: "Loading Python...",
    });
    try {
      const ctrl = new AbortController();
      const timer = setTimeout(() => ctrl.abort(), 450);
      const res = await fetch("/api/health", { signal: ctrl.signal });
      clearTimeout(timer);
      const contentType = res.headers.get("content-type") ?? "";
      if (res.ok && contentType.includes("application/json")) {
        const data = (await res.json()) as { ok?: boolean; version?: string };
        if (data.ok) {
          this.backend = "local-server";
          resolveBackend("local-server");
          this.setStatus({
            backend: "local-server",
            ready: true,
            detail: `Native Python v${data.version ?? "0.1.0"} connected`,
          });
          return;
        }
      }
    } catch {
      // Expected in static hosting -> boot browser Pyodide Web Worker
    }

    this.backend = "pyodide";
    resolveBackend("pyodide");
    this.worker = new Worker(new URL("./pyodide.worker.ts", import.meta.url), {
      type: "module",
    });

    await new Promise<void>((resolve, reject) => {
      if (!this.worker) return reject(new Error("Worker failed to create"));
      const onMsg = (ev: MessageEvent) => {
        const d = ev.data as {
          type: string;
          pyodideVersion?: string;
          numpyVersion?: string;
          warmupMs?: number;
          message?: string;
        };
        if (d.type === "READY") {
          this.worker?.removeEventListener("message", onMsg);
          this.setStatus({
            backend: "pyodide",
            ready: true,
            detail: `Python WASM ready (Pyodide ${d.pyodideVersion} · NumPy ${d.numpyVersion})`,
            warmupMs: d.warmupMs,
          });
          resolve();
        } else if (d.type === "INIT_ERROR") {
          this.worker?.removeEventListener("message", onMsg);
          this.setStatus({
            backend: "pyodide",
            ready: false,
            detail: `WASM init failed: ${d.message}`,
          });
          reject(new Error(d.message));
        }
      };
      this.worker.addEventListener("message", onMsg);
      this.worker.postMessage({ type: "INIT" });
    });
  }

  async waitReady(): Promise<void> {
    await this.startRuntime();
  }

  /** Terminate an in-flight conversion cleanly and spin up a fresh worker. */
  cancelRetarget(): void {
    for (const cancel of Array.from(this.activeCancelRejects)) {
      cancel();
    }
    this.activeCancelRejects.clear();
    if (this.worker) {
      this.worker.terminate();
      this.worker = null;
      this.initPromise = null;
      this.backendPromise = null;
      this.setStatus({
        backend: "pyodide",
        ready: false,
        detail: "Resetting Python runtime...",
      });
      void this.startRuntime();
    }
  }

  async fetchInitialLocalPair(): Promise<InitialPairPayload> {
    await this.startRuntime();
    const backend = await this.backendPromise;
    if (backend !== "local-server") {
      return { hasCustomInitial: false };
    }
    try {
      const res = await fetch("/api/initial-pair");
      if (!res.ok) return { hasCustomInitial: false };
      const meta = (await res.json()) as {
        hasSource: boolean;
        hasTarget: boolean;
        sourceName?: string;
        targetName?: string;
      };
      if (!meta.hasSource || !meta.hasTarget) return { hasCustomInitial: false };
      const [sBuf, tBuf] = await Promise.all([
        fetch("/api/initial-source").then((r) => r.arrayBuffer()),
        fetch("/api/initial-target").then((r) => r.arrayBuffer()),
      ]);
      return {
        hasCustomInitial: true,
        sourceName: meta.sourceName,
        targetName: meta.targetName,
        sourceBuffer: sBuf,
        targetBuffer: tBuf,
      };
    } catch {
      return { hasCustomInitial: false };
    }
  }

  async loadPair(
    pairId: string,
    sourceBuffer: ArrayBuffer,
    targetBuffer: ArrayBuffer
  ): Promise<LoadPairResponse> {
    await this.startRuntime();
    if (this.backend === "local-server") {
      const form = new FormData();
      form.append("pairId", pairId);
      form.append("source", new Blob([sourceBuffer]), "source.bin");
      form.append("target", new Blob([targetBuffer]), "target.bin");
      const res = await fetch("/api/load-pair", { method: "POST", body: form });
      const json = (await res.json()) as LoadPairResponse & {
        sourcePreviewBase64?: string;
        targetPreviewBase64?: string;
      };
      if (json.ok) {
        return {
          ...json,
          sourcePreviewBuffer: json.sourcePreviewBase64
            ? decodeBase64ToArrayBuffer(json.sourcePreviewBase64)
            : null,
          targetPreviewBuffer: json.targetPreviewBase64
            ? decodeBase64ToArrayBuffer(json.targetPreviewBase64)
            : null,
        };
      }
      return json;
    }

    const id = `req_${++this.reqSeq}`;
    const srcCopy = sourceBuffer.slice(0);
    const tgtCopy = targetBuffer.slice(0);
    const activeWorker = this.worker!;
    return new Promise<LoadPairResponse>((resolve) => {
      const cancelFn = () => {
        activeWorker.removeEventListener("message", handler);
        resolve({
          ok: false,
          code: "CANCELLED",
          message: "Conversion cancelled.",
          diagnostics: [],
        });
      };
      const handler = (ev: MessageEvent) => {
        const d = ev.data as { type: string; id?: string; result?: LoadPairResponse };
        if (d.type === "PAIR_LOADED" && d.id === id && d.result) {
          this.activeCancelRejects.delete(cancelFn);
          activeWorker.removeEventListener("message", handler);
          resolve(d.result);
        }
      };
      this.activeCancelRejects.add(cancelFn);
      activeWorker.addEventListener("message", handler);
      activeWorker.postMessage(
        { type: "LOAD_PAIR", id, pairId, sourceBuffer: srcCopy, targetBuffer: tgtCopy },
        [srcCopy, tgtCopy]
      );
    });
  }

  async retargetPair(
    pairId: string,
    config: RetargetConfigInput,
    options?: {
      sourceBuffer?: ArrayBuffer;
      targetBuffer?: ArrayBuffer;
      mappingOverrides?: Record<string, string> | null;
      onStage?: (stage: SolverStageId, payload: Record<string, unknown>) => void;
    }
  ): Promise<RetargetResponse> {
    await this.startRuntime();
    if (this.backend === "local-server") {
      const payload = {
        pairId,
        config,
        mappingOverrides: options?.mappingOverrides ?? null,
      };
      const res = await fetch("/api/retarget", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const json = (await res.json()) as RetargetResponse & {
        outputBase64?: string;
        outputPreviewBase64?: string;
        stages?: Array<{ stage: SolverStageId; payload: Record<string, unknown> }>;
      };
      if (json.stages && options?.onStage) {
        for (const st of json.stages) {
          options.onStage(st.stage, st.payload);
        }
      }
      if (json.ok && json.outputBase64) {
        return {
          ...json,
          outputBuffer: decodeBase64ToArrayBuffer(json.outputBase64),
          outputPreviewBuffer: json.outputPreviewBase64
            ? decodeBase64ToArrayBuffer(json.outputPreviewBase64)
            : null,
        };
      }
      return json;
    }

    const id = `req_${++this.reqSeq}`;
    const srcCopy = options?.sourceBuffer ? options.sourceBuffer.slice(0) : undefined;
    const tgtCopy = options?.targetBuffer ? options.targetBuffer.slice(0) : undefined;
    const transfers: ArrayBuffer[] = [];
    if (srcCopy) transfers.push(srcCopy);
    if (tgtCopy) transfers.push(tgtCopy);

    const activeWorker = this.worker!;
    return new Promise<RetargetResponse>((resolve) => {
      const cancelFn = () => {
        activeWorker.removeEventListener("message", handler);
        resolve({
          ok: false,
          code: "CANCELLED",
          message: "Conversion cancelled.",
          diagnostics: [],
        });
      };
      const handler = (ev: MessageEvent) => {
        const d = ev.data as {
          type: string;
          id?: string;
          stage?: SolverStageId;
          payload?: Record<string, unknown>;
          result?: RetargetResponse;
        };
        if (d.id !== id) return;
        if (d.type === "STAGE" && d.stage && options?.onStage) {
          options.onStage(d.stage, d.payload ?? {});
        } else if (d.type === "RETARGET_RESULT" && d.result) {
          this.activeCancelRejects.delete(cancelFn);
          activeWorker.removeEventListener("message", handler);
          resolve(d.result);
        }
      };
      this.activeCancelRejects.add(cancelFn);
      activeWorker.addEventListener("message", handler);
      activeWorker.postMessage(
        {
          type: "RETARGET",
          id,
          pairId,
          sourceBuffer: srcCopy,
          targetBuffer: tgtCopy,
          config,
          mappingOverrides: options?.mappingOverrides ?? null,
        },
        transfers
      );
    });
  }
}
