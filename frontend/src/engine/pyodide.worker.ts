/// <reference lib="webworker" />

const PYODIDE_VERSION = "0.29.3";
const PYODIDE_BASE = `https://cdn.jsdelivr.net/pyodide/v${PYODIDE_VERSION}/full/`;
const PYODIDE_MJS = `${PYODIDE_BASE}pyodide.mjs`;
const WHEEL_PATH = "/py/bone_snap-0.1.0-py3-none-any.whl";

interface PyodideProxy {
  toJs: (opts?: { dict_converter?: typeof Object.fromEntries }) => unknown;
  destroy?: () => void;
}

interface PyodideInstance {
  loadPackage: (pkgs: string | string[]) => Promise<void>;
  pyimport: (name: string) => PyodideProxy & {
    install: (url: string, deps?: boolean) => Promise<void>;
    load_pair: (pairId: string, src: Uint8Array, tgt: Uint8Array) => PyodideProxy;
    retarget_pair: (
      pairId: string,
      src: Uint8Array | null,
      tgt: Uint8Array | null,
      cfgJson: string,
      overridesJson: string | null,
      stageCb: (stage: string, payloadJson: string) => void
    ) => PyodideProxy;
  };
  runPythonAsync: (code: string) => Promise<unknown>;
}

let pyodideReady: Promise<PyodideInstance> | null = null;
let bridgeMod: ReturnType<PyodideInstance["pyimport"]> | null = null;

async function ensurePyodide(): Promise<{ py: PyodideInstance; bridge: ReturnType<PyodideInstance["pyimport"]> }> {
  if (!pyodideReady) {
    const started = performance.now();
    pyodideReady = (async () => {
      const mod = (await import(/* @vite-ignore */ PYODIDE_MJS)) as {
        loadPyodide: (opts: { indexURL: string }) => Promise<PyodideInstance>;
      };
      const py = await mod.loadPyodide({ indexURL: PYODIDE_BASE });
      await py.loadPackage(["numpy", "micropip"]);
      const wheelUrl = new URL(WHEEL_PATH, self.location.origin).href;
      (self as unknown as { _bs_wheel_url: string })._bs_wheel_url = wheelUrl;
      await py.runPythonAsync(`
import js, micropip
await micropip.install(str(js._bs_wheel_url), deps=False)
`);

      const info = await py.runPythonAsync(`
import json, numpy, bone_snap
import bone_snap.bridge as _b
json.dumps({
    "numpyVersion": numpy.__version__,
    "boneSnapVersion": bone_snap.__version__,
})
`);
      bridgeMod = py.pyimport("bone_snap.bridge");
      const meta = JSON.parse(String(info));
      self.postMessage({
        type: "READY",
        pyodideVersion: PYODIDE_VERSION,
        numpyVersion: meta.numpyVersion,
        boneSnapVersion: meta.boneSnapVersion,
        warmupMs: Math.round(performance.now() - started),
      });
      return py;
    })();
  }
  const py = await pyodideReady;
  if (!bridgeMod) {
    bridgeMod = py.pyimport("bone_snap.bridge");
  }
  return { py, bridge: bridgeMod };
}

function pyProxyToPlain<T>(proxy: unknown): T {
  if (proxy && typeof (proxy as PyodideProxy).toJs === "function") {
    const p = proxy as PyodideProxy;
    const jsVal = p.toJs({ dict_converter: Object.fromEntries });
    p.destroy?.();
    return jsVal as T;
  }
  return proxy as T;
}

self.onmessage = async (event: MessageEvent) => {
  const msg = event.data as {
    type: string;
    id?: string;
    pairId?: string;
    sourceBuffer?: ArrayBuffer;
    targetBuffer?: ArrayBuffer;
    config?: Record<string, unknown>;
    mappingOverrides?: Record<string, string> | null;
  };

  if (msg.type === "INIT") {
    try {
      await ensurePyodide();
    } catch (err) {
      self.postMessage({
        type: "INIT_ERROR",
        message: err instanceof Error ? err.message : String(err),
      });
    }
    return;
  }

  if (msg.type === "LOAD_PAIR") {
    try {
      const { py } = await ensurePyodide();
      const srcU8 = new Uint8Array(msg.sourceBuffer!);
      const tgtU8 = new Uint8Array(msg.targetBuffer!);
      (self as unknown as { _bs_src: Uint8Array; _bs_tgt: Uint8Array; _bs_pair: string })._bs_src = srcU8;
      (self as unknown as { _bs_tgt: Uint8Array })._bs_tgt = tgtU8;
      (self as unknown as { _bs_pair: string })._bs_pair = msg.pairId!;

      const pyRes = await py.runPythonAsync(`
import json, js
from bone_snap.bridge import load_pair
res = load_pair(str(js._bs_pair), js._bs_src.to_py(), js._bs_tgt.to_py())
s_prev = res.pop("sourcePreviewGlb", None)
t_prev = res.pop("targetPreviewGlb", None)
(json.dumps(res), s_prev, t_prev)
`);
      const tuple = pyProxyToPlain<[string, Uint8Array | null, Uint8Array | null]>(pyRes);
      const parsed = JSON.parse(String(tuple[0])) as Record<string, unknown>;
      const transfers: ArrayBuffer[] = [];
      if (tuple[1]) {
        const sU8 = tuple[1] instanceof Uint8Array ? tuple[1] : new Uint8Array(tuple[1]);
        const sCopy = new Uint8Array(sU8.byteLength);
        sCopy.set(sU8);
        parsed.sourcePreviewBuffer = sCopy.buffer;
        transfers.push(sCopy.buffer);
      }
      if (tuple[2]) {
        const tU8 = tuple[2] instanceof Uint8Array ? tuple[2] : new Uint8Array(tuple[2]);
        const tCopy = new Uint8Array(tU8.byteLength);
        tCopy.set(tU8);
        parsed.targetPreviewBuffer = tCopy.buffer;
        transfers.push(tCopy.buffer);
      }
      self.postMessage({ type: "PAIR_LOADED", id: msg.id, result: parsed }, transfers);
    } catch (err) {
      self.postMessage({
        type: "PAIR_LOADED",
        id: msg.id,
        result: {
          ok: false,
          code: "WORKER_ERROR",
          message: err instanceof Error ? err.message : String(err),
          diagnostics: [],
        },
      });
    }
    return;
  }

  if (msg.type === "RETARGET") {
    try {
      const { py } = await ensurePyodide();
      const g = self as unknown as Record<string, unknown>;
      g._bs_pair = msg.pairId!;
      g._bs_src = msg.sourceBuffer ? new Uint8Array(msg.sourceBuffer) : null;
      g._bs_tgt = msg.targetBuffer ? new Uint8Array(msg.targetBuffer) : null;
      g._bs_cfg = JSON.stringify(msg.config ?? {});
      g._bs_ovr = msg.mappingOverrides ? JSON.stringify(msg.mappingOverrides) : "";
      g._bs_emit = (stage: string, payloadJson: string) => {
        self.postMessage({
          type: "STAGE",
          id: msg.id,
          stage,
          payload: JSON.parse(payloadJson),
        });
      };

      const pyRes = await py.runPythonAsync(`
import json, js
from bone_snap.bridge import retarget_pair

def _cb(stage, payload):
    js._bs_emit(stage, json.dumps(payload))

src_arg = js._bs_src.to_py() if js._bs_src is not None else None
tgt_arg = js._bs_tgt.to_py() if js._bs_tgt is not None else None
cfg = json.loads(str(js._bs_cfg))
ovr_raw = str(js._bs_ovr)
ovr = json.loads(ovr_raw) if ovr_raw else None

res = retarget_pair(
    str(js._bs_pair),
    source_bytes=src_arg,
    target_bytes=tgt_arg,
    config_dict=cfg,
    mapping_overrides=ovr,
    stage_callback=_cb,
)
out_bytes = res.pop("outputBytes", None)
out_prev = res.pop("outputPreviewGlb", None)
(json.dumps(res), out_bytes, out_prev)
`);
      const tuple = pyProxyToPlain<[string, Uint8Array | null, Uint8Array | null]>(pyRes);
      const meta = JSON.parse(tuple[0]);
      const transfers: ArrayBuffer[] = [];
      if (meta.ok && tuple[1]) {
        const srcU8 = tuple[1] instanceof Uint8Array ? tuple[1] : new Uint8Array(tuple[1]);
        const tightCopy = new Uint8Array(srcU8.byteLength);
        tightCopy.set(srcU8);
        meta.outputBuffer = tightCopy.buffer;
        transfers.push(tightCopy.buffer);
      }
      if (meta.ok && tuple[2]) {
        const pU8 = tuple[2] instanceof Uint8Array ? tuple[2] : new Uint8Array(tuple[2]);
        const pCopy = new Uint8Array(pU8.byteLength);
        pCopy.set(pU8);
        meta.outputPreviewBuffer = pCopy.buffer;
        transfers.push(pCopy.buffer);
      }
      self.postMessage({ type: "RETARGET_RESULT", id: msg.id, result: meta }, transfers);
    } catch (err) {
      self.postMessage({
        type: "RETARGET_RESULT",
        id: msg.id,
        result: {
          ok: false,
          code: "WORKER_ERROR",
          message: err instanceof Error ? err.message : String(err),
          diagnostics: [],
        },
      });
    }
  }
};
