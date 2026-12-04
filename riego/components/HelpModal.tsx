"use client";

// HelpModal component
// Accessible pop-up dialog / bottom sheet explaining how Riego works.
// Phone: bottom sheet (max-height 90vh, scrollable).
// Desktop: centered card (max-width ~480px, rounded-3xl).

import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { useTranslations } from "next-intl";
import { CloseIcon, HelpCircleIcon } from "./icons";

const TIP_KEYS = ["tip1", "tip2", "tip3", "tip4", "tip5"] as const;

interface HelpModalProps {
  onClose: () => void;
  triggerRef?: React.RefObject<HTMLElement | null>;
}

export default function HelpModal({ onClose, triggerRef }: HelpModalProps) {
  const t = useTranslations("helpModal");
  const [mounted, setMounted] = useState(false);
  const dialogRef = useRef<HTMLDivElement>(null);
  const closeButtonRef = useRef<HTMLButtonElement>(null);

  useEffect(() => {
    setMounted(true);
  }, []);

  useEffect(() => {
    if (!mounted) return;

    // Save previous active element to restore focus on close if triggerRef is not provided
    const previousActiveElement = document.activeElement as HTMLElement | null;

    // Prevent page scrolling behind the modal
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    // Focus Close button inside panel
    const timer = setTimeout(() => {
      closeButtonRef.current?.focus();
    }, 50);

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        onClose();
        return;
      }

      // Trap focus inside modal dialog
      if (e.key === "Tab" && dialogRef.current) {
        const focusable = dialogRef.current.querySelectorAll<HTMLElement>(
          'button, [href], input, select, textarea, [tabindex]:not([tabindex="-1"])'
        );
        if (focusable.length === 0) return;

        const first = focusable[0];
        const last = focusable[focusable.length - 1];

        if (e.shiftKey && document.activeElement === first) {
          e.preventDefault();
          last.focus();
        } else if (!e.shiftKey && document.activeElement === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };

    window.addEventListener("keydown", handleKeyDown);

    return () => {
      clearTimeout(timer);
      document.body.style.overflow = originalOverflow;
      window.removeEventListener("keydown", handleKeyDown);

      // Return keyboard focus to the Help button
      if (triggerRef?.current) {
        triggerRef.current.focus();
      } else if (previousActiveElement) {
        previousActiveElement.focus();
      }
    };
  }, [mounted, onClose, triggerRef]);

  if (!mounted) return null;

  const modalContent = (
    <div className="fixed inset-0 z-50 flex items-end sm:items-center justify-center bg-black/50 p-0 sm:p-4 animate-in fade-in duration-200">
      {/* Click outside backdrop to close */}
      <div
        className="fixed inset-0"
        onClick={onClose}
        aria-hidden="true"
      />

      <div
        ref={dialogRef}
        role="dialog"
        aria-modal="true"
        aria-labelledby="help-modal-title"
        className="relative z-10 w-full sm:max-w-[480px] max-h-[90vh] overflow-y-auto bg-white rounded-t-3xl sm:rounded-3xl p-6 shadow-xl border border-[#DCD6C0] flex flex-col gap-5 animate-in fade-in slide-in-from-bottom-4 duration-200 motion-reduce:animate-none motion-reduce:transition-none"
      >
        {/* Header: Title with icon and accessible close button */}
        <div className="flex items-center justify-between gap-3 pb-3 border-b border-[#F2EFE4]">
          <div className="flex items-center gap-2.5 min-w-0">
            <div className="w-10 h-10 rounded-xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-[#235334] shrink-0">
              <HelpCircleIcon className="w-5 h-5" />
            </div>
            <h2
              id="help-modal-title"
              className="text-xl sm:text-2xl font-extrabold text-[#1B2D21] leading-tight"
            >
              {t("title")}
            </h2>
          </div>

          <button
            type="button"
            onClick={onClose}
            aria-label={t("close")}
            className="min-w-[44px] min-h-[44px] sm:min-w-[48px] sm:min-h-[48px] rounded-xl flex items-center justify-center text-[#5F6E62] hover:text-[#1B2D21] hover:bg-[#FAF7EE] active:scale-95 transition-all shrink-0 cursor-pointer"
          >
            <CloseIcon className="w-6 h-6" />
          </button>
        </div>

        {/* Short list of one-sentence tips */}
        <ul className="flex flex-col gap-3">
          {TIP_KEYS.map((tipKey, idx) => (
            <li
              key={tipKey}
              className="flex items-start gap-3 p-3.5 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0]"
            >
              <span className="w-6 h-6 rounded-full bg-[#235334] text-[#FAF7EE] font-bold text-xs flex items-center justify-center shrink-0 mt-0.5">
                {idx + 1}
              </span>
              <p className="text-sm sm:text-base font-medium text-[#1B2D21] leading-snug">
                {t(`tips.${tipKey}`)}
              </p>
            </li>
          ))}
        </ul>

        {/* Primary Close Button (at least 56px) */}
        <button
          type="button"
          ref={closeButtonRef}
          onClick={onClose}
          className="w-full min-h-[56px] rounded-2xl bg-[#235334] hover:bg-[#1A3E27] active:scale-95 text-[#FAF7EE] font-bold text-base shadow-sm transition-all flex items-center justify-center cursor-pointer"
        >
          {t("close")}
        </button>
      </div>
    </div>
  );

  return createPortal(modalContent, document.body);
}
