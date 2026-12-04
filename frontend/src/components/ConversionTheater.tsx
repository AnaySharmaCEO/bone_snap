import { CheckCircle2, Cpu, Footprints, Layers, PackageCheck, ScanSearch } from "lucide-react";
import type { SolverStageId } from "../types/boneSnap";

export interface StageStepState {
  id: SolverStageId;
  label: string;
  detail: string;
}

const STAGES: Array<{ id: SolverStageId; title: string; subtitle: string }> = [
  { id: "scan", title: "Scan", subtitle: "Parse GLB · Rest Matrices & Axes" },
  { id: "map", title: "Map", subtitle: "Structural + Lexical + Symmetry" },
  { id: "align", title: "Align", subtitle: "Canonical Pose & N-to-M Chains" },
  { id: "ik", title: "IK Lock", subtitle: "2-Bone Stance Contact & RDP" },
  { id: "pack", title: "Pack", subtitle: "Pass-Through Binary GLB / FBX" },
];

interface ConversionTheaterProps {
  active: boolean;
  currentStage: SolverStageId | null;
  completedStages: Set<SolverStageId>;
  stagePayloads: Partial<Record<SolverStageId, Record<string, unknown>>>;
}

function StageIcon({ id, done, active }: { id: SolverStageId; done: boolean; active: boolean }) {
  if (done) return <CheckCircle2 className="h-4 w-4 text-emerald-400" />;
  const cls = `h-4 w-4 ${active ? "text-cyan-300 animate-pulse" : "text-slate-500"}`;
  switch (id) {
    case "scan":
      return <ScanSearch className={cls} />;
    case "map":
      return <Layers className={cls} />;
    case "align":
      return <Cpu className={cls} />;
    case "ik":
      return <Footprints className={cls} />;
    case "pack":
      return <PackageCheck className={cls} />;
  }
}

export function ConversionTheater({
  active,
  currentStage,
  completedStages,
  stagePayloads,
}: ConversionTheaterProps) {
  if (!active && completedStages.size === 0) return null;

  return (
    <div className="rounded-xl border border-slate-800/90 bg-[#0d1320]/90 px-4 py-3 backdrop-blur-md">
      <div className="mb-2 flex items-center justify-between text-xs">
        <span className="font-mono uppercase tracking-wider text-slate-400">
          {active ? "Solver Pipeline Executing" : "Last Solve Pipeline"}
        </span>
        {active && (
          <span className="inline-flex items-center gap-1.5 font-mono text-[11px] text-cyan-300">
            <span className="h-2 w-2 rounded-full bg-cyan-400 animate-ping" />
            Running NumPy Vector Core
          </span>
        )}
      </div>

      <div className="grid grid-cols-2 gap-2 sm:grid-cols-5">
        {STAGES.map((st) => {
          const isDone = completedStages.has(st.id);
          const isCur = active && currentStage === st.id && !isDone;
          const payload = stagePayloads[st.id];
          let metric = st.subtitle;
          if (payload) {
            if (st.id === "scan" && typeof payload.targetJoints === "number") {
              metric = `${payload.sourceJoints ?? "?"} -> ${payload.targetJoints} joints`;
            } else if (st.id === "map" && typeof payload.confidence === "number") {
              metric = `${Math.round(payload.confidence * 100)}% conf · ${payload.mappedCount ?? "?"} links`;
            } else if (st.id === "align" && typeof payload.maxRestDeg === "number") {
              metric = `Δ ${Number(payload.maxRestDeg).toFixed(1)}° rest align`;
            } else if (st.id === "ik" && typeof payload.footSlideAfterCmS === "number") {
              metric = `Slide ${Number(payload.footSlideAfterCmS).toFixed(1)} cm/s`;
            } else if (st.id === "pack" && typeof payload.outputBytes === "number") {
              const fmt =
                typeof payload.outputFormat === "string"
                  ? payload.outputFormat.toUpperCase()
                  : "GLB";
              metric = `${(Number(payload.outputBytes) / 1024).toFixed(0)} KB valid ${fmt}`;
            }
          }

          return (
            <div
              key={st.id}
              className={`flex flex-col gap-1 rounded-lg border px-2.5 py-2 transition-colors ${
                isDone
                  ? "border-emerald-500/35 bg-emerald-500/5"
                  : isCur
                    ? "border-cyan-400/50 bg-cyan-500/10"
                    : "border-slate-800/80 bg-slate-900/50"
              }`}
            >
              <div className="flex items-center justify-between gap-2">
                <span className="text-xs font-semibold text-slate-200">{st.title}</span>
                <StageIcon id={st.id} done={isDone} active={isCur} />
              </div>
              <span className="truncate font-mono text-[10px] text-slate-400" title={metric}>
                {metric}
              </span>
            </div>
          );
        })}
      </div>
    </div>
  );
}
