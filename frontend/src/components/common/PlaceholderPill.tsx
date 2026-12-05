interface PlaceholderPillProps {
  label: string;
}

/**
 * Visible neutral dashed marker used in preview/local builds whenever copy or links are undecided.
 * Amber is intentionally not used here because amber is reserved exclusively for Source motion.
 */
export function PlaceholderPill({ label }: PlaceholderPillProps) {
  return (
    <span className="inline-flex items-center rounded-md border border-dashed border-[#2A3140] bg-[#11141B] px-2 py-0.5 font-mono text-[12px] text-[#98A2B3]">
      [PLACEHOLDER: {label}]
    </span>
  );
}
