const d="0.29.3",l=`https://cdn.jsdelivr.net/pyodide/v${d}/full/`,b=`${l}pyodide.mjs`,m="/py/bone_snap-0.1.0-py3-none-any.whl";let y=null,f=null;async function u(){if(!y){const e=performance.now();y=(async()=>{const r=await(await import(b)).loadPyodide({indexURL:l});await r.loadPackage(["numpy","micropip"]);const c=new URL(m,self.location.origin).href;self._bs_wheel_url=c,await r.runPythonAsync(`
import js, micropip
await micropip.install(str(js._bs_wheel_url), deps=False)
`);const o=await r.runPythonAsync(`
import json, numpy, bone_snap
import bone_snap.bridge as _b
json.dumps({
    "numpyVersion": numpy.__version__,
    "boneSnapVersion": bone_snap.__version__,
})
`);f=r.pyimport("bone_snap.bridge");const t=JSON.parse(String(o));return self.postMessage({type:"READY",pyodideVersion:d,numpyVersion:t.numpyVersion,boneSnapVersion:t.boneSnapVersion,warmupMs:Math.round(performance.now()-e)}),r})()}const i=await y;return f||(f=i.pyimport("bone_snap.bridge")),{py:i,bridge:f}}function g(i){var e;if(i&&typeof i.toJs=="function"){const s=i,r=s.toJs({dict_converter:Object.fromEntries});return(e=s.destroy)==null||e.call(s),r}return i}self.onmessage=async i=>{const e=i.data;if(e.type==="INIT"){try{await u()}catch(s){self.postMessage({type:"INIT_ERROR",message:s instanceof Error?s.message:String(s)})}return}if(e.type==="LOAD_PAIR"){try{const{py:s}=await u(),r=new Uint8Array(e.sourceBuffer),c=new Uint8Array(e.targetBuffer);self._bs_src=r,self._bs_tgt=c,self._bs_pair=e.pairId;const o=await s.runPythonAsync(`
import json, js
from bone_snap.bridge import load_pair
res = load_pair(str(js._bs_pair), js._bs_src.to_py(), js._bs_tgt.to_py())
s_prev = res.pop("sourcePreviewGlb", None)
t_prev = res.pop("targetPreviewGlb", None)
(json.dumps(res), s_prev, t_prev)
`),t=g(o),p=JSON.parse(String(t[0])),a=[];if(t[1]){const n=t[1]instanceof Uint8Array?t[1]:new Uint8Array(t[1]),_=new Uint8Array(n.byteLength);_.set(n),p.sourcePreviewBuffer=_.buffer,a.push(_.buffer)}if(t[2]){const n=t[2]instanceof Uint8Array?t[2]:new Uint8Array(t[2]),_=new Uint8Array(n.byteLength);_.set(n),p.targetPreviewBuffer=_.buffer,a.push(_.buffer)}self.postMessage({type:"PAIR_LOADED",id:e.id,result:p},a)}catch(s){self.postMessage({type:"PAIR_LOADED",id:e.id,result:{ok:!1,code:"WORKER_ERROR",message:s instanceof Error?s.message:String(s),diagnostics:[]}})}return}if(e.type==="RETARGET")try{const{py:s}=await u(),r=self;r._bs_pair=e.pairId,r._bs_src=e.sourceBuffer?new Uint8Array(e.sourceBuffer):null,r._bs_tgt=e.targetBuffer?new Uint8Array(e.targetBuffer):null,r._bs_cfg=JSON.stringify(e.config??{}),r._bs_ovr=e.mappingOverrides?JSON.stringify(e.mappingOverrides):"",r._bs_emit=(a,n)=>{self.postMessage({type:"STAGE",id:e.id,stage:a,payload:JSON.parse(n)})};const c=await s.runPythonAsync(`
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
`),o=g(c),t=JSON.parse(o[0]),p=[];if(t.ok&&o[1]){const a=o[1]instanceof Uint8Array?o[1]:new Uint8Array(o[1]),n=new Uint8Array(a.byteLength);n.set(a),t.outputBuffer=n.buffer,p.push(n.buffer)}if(t.ok&&o[2]){const a=o[2]instanceof Uint8Array?o[2]:new Uint8Array(o[2]),n=new Uint8Array(a.byteLength);n.set(a),t.outputPreviewBuffer=n.buffer,p.push(n.buffer)}self.postMessage({type:"RETARGET_RESULT",id:e.id,result:t},p)}catch(s){self.postMessage({type:"RETARGET_RESULT",id:e.id,result:{ok:!1,code:"WORKER_ERROR",message:s instanceof Error?s.message:String(s),diagnostics:[]}})}};
