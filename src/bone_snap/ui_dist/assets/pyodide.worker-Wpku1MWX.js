const f="0.29.3",d=`https://cdn.jsdelivr.net/pyodide/v${f}/full/`,g=`${d}pyodide.mjs`,l="/py/bone_snap-0.1.0-py3-none-any.whl";let c=null,_=null;async function y(){if(!c){const s=performance.now();c=(async()=>{const t=await(await import(g)).loadPyodide({indexURL:d});await t.loadPackage(["numpy","micropip"]);const a=new URL(l,self.location.origin).href;self._bs_wheel_url=a,await t.runPythonAsync(`
import js, micropip
await micropip.install(str(js._bs_wheel_url), deps=False)
`);const n=await t.runPythonAsync(`
import json, numpy, bone_snap
import bone_snap.bridge as _b
json.dumps({
    "numpyVersion": numpy.__version__,
    "boneSnapVersion": bone_snap.__version__,
})
`);_=t.pyimport("bone_snap.bridge");const o=JSON.parse(String(n));return self.postMessage({type:"READY",pyodideVersion:f,numpyVersion:o.numpyVersion,boneSnapVersion:o.boneSnapVersion,warmupMs:Math.round(performance.now()-s)}),t})()}const r=await c;return _||(_=r.pyimport("bone_snap.bridge")),{py:r,bridge:_}}function u(r){var s;if(r&&typeof r.toJs=="function"){const e=r,t=e.toJs({dict_converter:Object.fromEntries});return(s=e.destroy)==null||s.call(e),t}return r}self.onmessage=async r=>{const s=r.data;if(s.type==="INIT"){try{await y()}catch(e){self.postMessage({type:"INIT_ERROR",message:e instanceof Error?e.message:String(e)})}return}if(s.type==="LOAD_PAIR"){try{const{py:e}=await y(),t=new Uint8Array(s.sourceBuffer),a=new Uint8Array(s.targetBuffer);self._bs_src=t,self._bs_tgt=a,self._bs_pair=s.pairId;const n=await e.runPythonAsync(`
import json, js
from bone_snap.bridge import load_pair
res = load_pair(str(js._bs_pair), js._bs_src.to_py(), js._bs_tgt.to_py())
json.dumps(res)
`),o=JSON.parse(String(n));self.postMessage({type:"PAIR_LOADED",id:s.id,result:o})}catch(e){self.postMessage({type:"PAIR_LOADED",id:s.id,result:{ok:!1,code:"WORKER_ERROR",message:e instanceof Error?e.message:String(e),diagnostics:[]}})}return}if(s.type==="RETARGET")try{const{py:e}=await y(),t=self;t._bs_pair=s.pairId,t._bs_src=s.sourceBuffer?new Uint8Array(s.sourceBuffer):null,t._bs_tgt=s.targetBuffer?new Uint8Array(s.targetBuffer):null,t._bs_cfg=JSON.stringify(s.config??{}),t._bs_ovr=s.mappingOverrides?JSON.stringify(s.mappingOverrides):"",t._bs_emit=(p,i)=>{self.postMessage({type:"STAGE",id:s.id,stage:p,payload:JSON.parse(i)})};const a=await e.runPythonAsync(`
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
(json.dumps(res), out_bytes)
`),n=u(a),o=JSON.parse(n[0]);if(o.ok&&n[1]){const p=n[1]instanceof Uint8Array?n[1]:new Uint8Array(n[1]),i=new Uint8Array(p.byteLength);i.set(p),o.outputBuffer=i.buffer,self.postMessage({type:"RETARGET_RESULT",id:s.id,result:o},[i.buffer])}else self.postMessage({type:"RETARGET_RESULT",id:s.id,result:o})}catch(e){self.postMessage({type:"RETARGET_RESULT",id:s.id,result:{ok:!1,code:"WORKER_ERROR",message:e instanceof Error?e.message:String(e),diagnostics:[]}})}};
