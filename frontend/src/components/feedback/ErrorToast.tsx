import { AlertTriangle, Info, X } from "lucide-react";

export interface ToastNotice {
  id: string;
  severity: "error" | "warning" | "info";
  title: string;
  message: string;
  actionLabel?: string;
  onAction?: () => void;
}

interface ErrorToastProps {
  notices: ToastNotice[];
  onDismiss: (id: string) => void;
}

export function ErrorToast({ notices, onDismiss }: ErrorToastProps) {
  if (notices.length === 0) return null;

  return (
    <div
      className="pointer-events-none fixed right-4 bottom-4 z-[60] flex w-full max-w-sm flex-col gap-2.5"
      aria-live="assertive"
    >
      {notices.map((n) => {
        const isWarn = n.severity === "warning";
        const isInfo = n.severity === "info";
        return (
          <div
            key={n.id}
            role="alert"
            className={`pointer-events-auto flex items-start gap-3 rounded-xl border px-3.5 py-3 shadow-2xl backdrop-blur-md ${
              isWarn
                ? "border-[#FBBF24]/35 bg-[#191D29]/95 text-[#F4F5F7]"
                : isInfo
                  ? "border-[#5EEAD4]/30 bg-[#191D29]/95 text-[#F4F5F7]"
                  : "border-[#F87171]/40 bg-[#1A1216]/95 text-[#F4F5F7]"
            }`}
          >
            {isInfo ? (
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#5EEAD4]" />
            ) : (
              <AlertTriangle
                className={`mt-0.5 h-4 w-4 shrink-0 ${
                  isWarn ? "text-[#FBBF24]" : "text-[#F87171]"
                }`}
              />
            )}
            <div className="min-w-0 flex-1">
              <div className="text-xs font-semibold text-[#F4F5F7]">{n.title}</div>
              <p className="mt-0.5 text-xs leading-relaxed text-[#9CA3AF]">{n.message}</p>
              {n.actionLabel && n.onAction && (
                <button
                  type="button"
                  onClick={n.onAction}
                  className="mt-2 rounded-md border border-white/[0.14] bg-white/[0.04] px-2.5 py-1 text-[11px] font-medium text-[#5EEAD4] hover:border-[#5EEAD4]/40 hover:bg-[#5EEAD4]/10"
                >
                  {n.actionLabel}
                </button>
              )}
            </div>
            <button
              type="button"
              aria-label="Dismiss notification"
              onClick={() => onDismiss(n.id)}
              className="rounded-md p-1 text-[#6B7280] hover:bg-white/[0.06] hover:text-[#F4F5F7]"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
