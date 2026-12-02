const y="0.29.3",f=`https://cdn.jsdelivr.net/npm/pyodide@${y}/dist/`,g=`${f}pyodide.mjs`,l="/py/bone_snap-0.1.0-py3-none-any.whl";let c=null,_=null;async function d(){if(!c){const s=performance.now();c=(async()=>{var p;const t=await(await import(g)).loadPyodide({indexURL:f});await t.loadPackage(["numpy","micropip"]);const i=new URL(l,self.location.origin).href,r=t.pyimport("micropip");await r.install(i,!1),(p=r.destroy)==null||p.call(r);const n=await t.runPythonAsync(`
import json, numpy, bone_snap
import bone_snap.bridge as _b
json.dumps({
    "numpyVersion": numpy.__version__,
    "boneSnapVersion": bone_snap.__version__,
})
`);_=t.pyimport("bone_snap.bridge");const a=JSON.parse(String(n));return self.postMessage({type:"READY",pyodideVersion:y,numpyVersion:a.numpyVersion,boneSnapVersion:a.boneSnapVersion,warmupMs:Math.round(performance.now()-s)}),t})()}const o=await c;return _||(_=o.pyimport("bone_snap.bridge")),{py:o,bridge:_}}function u(o){var s;if(o&&typeof o.toJs=="function"){const e=o,t=e.toJs({dict_converter:Object.fromEntries});return(s=e.destroy)==null||s.call(e),t}return o}self.onmessage=async o=>{const s=o.data;if(s.type==="INIT"){try{await d()}catch(e){self.postMessage({type:"INIT_ERROR",message:e instanceof Error?e.message:String(e)})}return}if(s.type==="LOAD_PAIR"){try{const{py:e}=await d(),t=new Uint8Array(s.sourceBuffer),i=new Uint8Array(s.targetBuffer);self._bs_src=t,self._bs_tgt=i,self._bs_pair=s.pairId;const r=await e.runPythonAsync(`
import json, js
from bone_snap.bridge import load_pair
res = load_pair(str(js._bs_pair), js._bs_src.to_py(), js._bs_tgt.to_py())
json.dumps(res)
`),n=JSON.parse(String(r));self.postMessage({type:"PAIR_LOADED",id:s.id,result:n})}catch(e){self.postMessage({type:"PAIR_LOADED",id:s.id,result:{ok:!1,code:"WORKER_ERROR",message:e instanceof Error?e.message:String(e),diagnostics:[]}})}return}if(s.type==="RETARGET")try{const{py:e}=await d(),t=self;t._bs_pair=s.pairId,t._bs_src=s.sourceBuffer?new Uint8Array(s.sourceBuffer):null,t._bs_tgt=s.targetBuffer?new Uint8Array(s.targetBuffer):null,t._bs_cfg=JSON.stringify(s.config??{}),t._bs_ovr=s.mappingOverrides?JSON.stringify(s.mappingOverrides):"",t._bs_emit=(a,p)=>{self.postMessage({type:"STAGE",id:s.id,stage:a,payload:JSON.parse(p)})};const i=await e.runPythonAsync(`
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
`),r=u(i),n=JSON.parse(r[0]);if(n.ok&&r[1]){const a=new Uint8Array(r[1]).buffer;n.outputBuffer=a,self.postMessage({type:"RETARGET_RESULT",id:s.id,result:n},[a])}else self.postMessage({type:"RETARGET_RESULT",id:s.id,result:n})}catch(e){self.postMessage({type:"RETARGET_RESULT",id:s.id,result:{ok:!1,code:"WORKER_ERROR",message:e instanceof Error?e.message:String(e),diagnostics:[]}})}};
