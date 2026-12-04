const FEATURES = [
  "4-Quadrant .FBX ↔ .GLB Cross Matrix",
  "Analytical Foot-Lock 2-Bone IK",
  "PreRotation & Forearm Twist Safe",
  "Automatic 150m → 1.75m Scale Normalization",
  "3D Interactive Bone Correspondence Modal",
  "100% Client-Side · Zero Server Uploads",
];

export function FeaturesStrip() {
  return (
    <section className="relative z-20 border-t border-white/[0.08] bg-[#13161F]/50 py-10">
      <div className="mx-auto max-w-[1200px] px-4 sm:px-6">
        <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-3">
          {FEATURES.map((feat) => (
            <div
              key={feat}
              className="flex items-center gap-2.5 rounded-xl border border-white/[0.07] bg-[#13161F] px-3.5 py-2.5 text-xs font-medium text-[#F4F5F7]"
            >
              <span className="h-1.5 w-1.5 shrink-0 rounded-full bg-[#5EEAD4]" />
              <span>{feat}</span>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
