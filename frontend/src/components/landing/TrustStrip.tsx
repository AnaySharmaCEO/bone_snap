import { Check } from "lucide-react";

const TRUST_ITEMS = [
  "No sign-up",
  "Nothing uploaded",
  "Works with .glb and .fbx",
  "Runs in a modern browser",
];

export function TrustStrip() {
  return (
    <section
      aria-label="Core guarantees"
      className="relative z-20 border-y border-[#1B2030] bg-[#0D1016] py-5"
    >
      <div className="mx-auto grid max-w-[1200px] grid-cols-2 gap-4 px-6 sm:grid-cols-4">
        {TRUST_ITEMS.map((item) => (
          <div key={item} className="flex items-center justify-start gap-2.5 sm:justify-center">
            <Check className="h-4 w-4 shrink-0 text-[#5EEAD4]" aria-hidden="true" />
            <span className="text-[14px] font-medium text-[#EDEFF4]">{item}</span>
          </div>
        ))}
      </div>
    </section>
  );
}
