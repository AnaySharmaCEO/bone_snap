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
            className={`pointer-events-auto flex items-start gap-3 rounded-xl border px-4 py-3.5 shadow-2xl backdrop-blur-md ${
              isInfo
                ? "border-[#5EEAD4]/35 bg-[#11141B]/95 text-[#EDEFF4]"
                : isWarn
                  ? "border-[#2A3140] bg-[#11141B]/95 text-[#EDEFF4]"
                  : "border-[#FF8A8A]/45 bg-[#191115]/95 text-[#EDEFF4]"
            }`}
          >
            {isInfo ? (
              <Info className="mt-0.5 h-4 w-4 shrink-0 text-[#5EEAD4]" />
            ) : (
              <AlertTriangle
                className={`mt-0.5 h-4 w-4 shrink-0 ${
                  isWarn ? "text-[#98A2B3]" : "text-[#FF8A8A]"
                }`}
              />
            )}
            <div className="min-w-0 flex-1">
              <div className="text-xs font-semibold text-[#EDEFF4]">{n.title}</div>
              <p className="mt-0.5 text-xs leading-relaxed text-[#98A2B3]">{n.message}</p>
              {n.actionLabel && n.onAction && (
                <button
                  type="button"
                  onClick={n.onAction}
                  className={`mt-2 text-[11px] font-medium underline underline-offset-2 ${
                    isInfo
                      ? "text-[#5EEAD4] hover:text-[#99F6E4]"
                      : "text-[#FF8A8A] hover:text-[#EDEFF4]"
                  }`}
                >
                  {n.actionLabel}
                </button>
              )}
            </div>
            <button
              type="button"
              aria-label="Dismiss notification"
              onClick={() => onDismiss(n.id)}
              className="rounded-md p-1 text-[#8791A3] hover:bg-white/[0.06] hover:text-[#EDEFF4]"
            >
              <X className="h-3.5 w-3.5" />
            </button>
          </div>
        );
      })}
    </div>
  );
}
