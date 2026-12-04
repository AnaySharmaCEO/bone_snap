import { Cpu, Download, UploadCloud } from "lucide-react";

const STEPS = [
  {
    step: "01",
    icon: UploadCloud,
    title: "Drop Motion & Character",
    body: "Load any .fbx (Binary or ASCII) or .glb source animation alongside your target character mesh.",
  },
  {
    step: "02",
    icon: Cpu,
    title: "Auto-Map & Snap",
    body: "Handles A/T-pose mismatch, unnamed bones, twist chains, 150m unscaled rigs, and foot-contact 2-bone IK.",
  },
  {
    step: "03",
    icon: Download,
    title: "Export GLB or FBX",
    body: "Download ready-to-animate .glb or .fbx files with preserved materials, UVs, and skinning.",
  },
];

export function HowItWorks() {
  return (
    <section
      id="how-it-works"
      className="relative z-20 border-t border-white/[0.08] bg-[#0A0C11] py-16 sm:py-20"
    >
      <div className="mx-auto max-w-[1200px] px-4 sm:px-6">
        <div className="max-w-xl">
          <h2 className="font-display text-2xl font-semibold tracking-tight text-[#F4F5F7] sm:text-3xl">
            How it works
          </h2>
          <p className="mt-2 text-sm text-[#9CA3AF]">
            Deterministic pure-Python kinematics compiled cleanly to WebAssembly.
          </p>
        </div>

        <div className="mt-8 grid gap-4 md:grid-cols-3">
          {STEPS.map((item) => {
            const Icon = item.icon;
            return (
              <div
                key={item.step}
                className="rounded-2xl border border-white/[0.08] bg-[#13161F] p-5"
              >
                <div className="flex items-center justify-between">
                  <div className="flex h-10 w-10 items-center justify-center rounded-xl border border-[#5EEAD4]/25 bg-[#5EEAD4]/10 text-[#5EEAD4]">
                    <Icon className="h-5 w-5" />
                  </div>
                  <span className="font-mono text-xs text-[#6B7280]">{item.step}</span>
                </div>
                <h3 className="mt-4 font-display text-base font-semibold text-[#F4F5F7]">
                  {item.title}
                </h3>
                <p className="mt-1.5 text-sm leading-relaxed text-[#9CA3AF]">{item.body}</p>
              </div>
            );
          })}
        </div>
      </div>
    </section>
  );
}
