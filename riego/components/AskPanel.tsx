"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { createPortal } from "react-dom";
import { CloseIcon, SendIcon } from "./icons";
import { askFieldQuestion, ApiError } from "../lib/api";
import { FieldAnswer } from "../lib/types";

interface ChatEntry {
  id: number;
  question: string;
  state:
    | { status: "loading" }
    | { status: "success"; data: FieldAnswer }
    | { status: "error"; isOffline: boolean };
}

interface AskPanelProps {
  fieldId: number;
  fieldName: string;
  headline: string;
  onClose: () => void;
  triggerRef?: React.RefObject<HTMLButtonElement | null>;
}

export default function AskPanel({
  fieldId,
  fieldName,
  headline,
  onClose,
  triggerRef,
}: AskPanelProps) {
  const [chatEntries, setChatEntries] = useState<ChatEntry[]>([]);
  const [questionInput, setQuestionInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const activeReqId = useRef(0);
  const entryCounter = useRef(0);
  const dialogRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const isClosingRef = useRef(false);
  const [mounted, setMounted] = useState(false);

  useEffect(() => {
    setMounted(true);
  }, []);

  // Scroll lock + Escape + history Back + focus management
  useEffect(() => {
    const prevActive = document.activeElement as HTMLElement | null;
    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    // History back button support
    history.pushState({ askPanel: true }, "");

    const handlePopState = () => {
      if (isClosingRef.current) return;
      isClosingRef.current = true;
      onClose();
    };
    window.addEventListener("popstate", handlePopState);

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        handleClose();
        return;
      }
      // Focus trap
      if (e.key === "Tab" && dialogRef.current) {
        const focusable = dialogRef.current.querySelectorAll<HTMLElement>(
          'button, input, textarea, [tabindex]:not([tabindex="-1"])'
        );
        if (!focusable.length) return;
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
      document.body.style.overflow = originalOverflow;
      window.removeEventListener("popstate", handlePopState);
      window.removeEventListener("keydown", handleKeyDown);
      // Pop synthetic history state only if closed via button/Escape (not Back)
      if (!isClosingRef.current && history.state?.askPanel) {
        isClosingRef.current = true;
        history.back();
      }
      // Cancel any in-flight request
      activeReqId.current += 1;
      // Return focus to trigger button
      const target = triggerRef?.current ?? prevActive;
      if (target && typeof target.focus === "function") {
        target.focus();
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [onClose, triggerRef]);

  // handleClose: guards against double-close
  const handleClose = useCallback(() => {
    if (isClosingRef.current) return;
    isClosingRef.current = true;
    onClose();
  }, [onClose]);

  // Scroll to bottom when new entries arrive
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [chatEntries]);

  const handleSend = async () => {
    const q = questionInput.trim();
    if (!q || isLoading) return;
    setQuestionInput("");
    setIsLoading(true);

    const myId = entryCounter.current++;
    const reqId = ++activeReqId.current;

    setChatEntries((prev) => [
      ...prev,
      { id: myId, question: q, state: { status: "loading" } },
    ]);

    try {
      const data = await askFieldQuestion(fieldId, q);
      if (activeReqId.current === reqId) {
        setChatEntries((prev) =>
          prev.map((e) =>
            e.id === myId ? { ...e, state: { status: "success", data } } : e
          )
        );
        setIsLoading(false);
      }
    } catch (err: unknown) {
      if (activeReqId.current === reqId) {
        const isOffline =
          err instanceof ApiError && (err.status === 0 || err.status == null);
        setChatEntries((prev) =>
          prev.map((e) =>
            e.id === myId
              ? { ...e, state: { status: "error", isOffline } }
              : e
          )
        );
        setIsLoading(false);
      }
    }
  };

  const handleInputKeyDown = (e: React.KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleSend();
    }
  };

  if (!mounted) return null;

  const panelContent = (
    <div
      className="fixed inset-0 z-[9999] flex flex-col bg-[#FAF7EE]"
      style={{ height: "100dvh" }}
      role="dialog"
      aria-modal="true"
      aria-label={`Ask about ${fieldName}`}
      ref={dialogRef}
    >
      {/* Header */}
      <div
        className="flex items-start gap-3 px-4 pb-3 border-b border-[#E3DEC3] shrink-0"
        style={{ paddingTop: "max(1rem, env(safe-area-inset-top))" }}
      >
        <button
          type="button"
          onClick={handleClose}
          aria-label="Close"
          className="min-w-[56px] min-h-[56px] w-14 h-14 shrink-0 flex items-center justify-center rounded-2xl bg-[#EFEAD8] hover:bg-[#E3DEC3] active:scale-95 transition-all border border-[#D1CAAD] cursor-pointer"
        >
          <CloseIcon className="w-5 h-5 text-[#1B2D21]" />
        </button>
        <div className="flex-1 min-w-0 flex flex-col gap-1 justify-center py-2">
          <p className="text-base font-semibold text-[#1B2D21] break-words leading-snug">
            Ask about {fieldName}
          </p>
          {headline ? (
            <p className="text-sm text-[#5F6E62] break-words leading-snug">
              {headline}
            </p>
          ) : null}
        </div>
      </div>

      {/* Chat area */}
      <div className="flex-1 overflow-y-auto px-4 py-4 flex flex-col gap-4 min-h-0">
        {chatEntries.length === 0 && (
          <p className="text-sm text-[#5F6E62] text-center mt-8">
            Ask about today&apos;s advice.
          </p>
        )}
        {chatEntries.map((entry) => (
          <div key={entry.id} className="flex flex-col gap-2 min-w-0 w-full">
            {/* Farmer's question bubble */}
            <div className="self-end max-w-[85%] min-w-0">
              <div className="bg-[#235334] text-[#FAF7EE] rounded-3xl px-4 py-3 text-sm break-words leading-snug">
                {entry.question}
              </div>
            </div>
            {/* Answer */}
            {entry.state.status === "loading" && (
              <div className="self-start">
                <p className="text-sm text-[#5F6E62] animate-pulse">
                  Finding an answer...
                </p>
              </div>
            )}
            {entry.state.status === "error" && (
              <div className="self-start max-w-[85%] min-w-0">
                <div className="bg-[#EFEAD8] rounded-3xl px-4 py-3 text-sm text-[#1B2D21] break-words leading-snug border border-[#D1CAAD]">
                  {entry.state.isOffline
                    ? "No internet. Try again when connected."
                    : "Could not get an answer. Try again."}
                </div>
              </div>
            )}
            {entry.state.status === "success" && (
              <div className="self-start max-w-[85%] min-w-0">
                <div className="bg-white rounded-3xl px-4 py-3 flex flex-col gap-1.5 border border-[#E3DEC3]">
                  {(entry.state.data.lines &&
                  entry.state.data.lines.length > 0
                    ? entry.state.data.lines
                    : [entry.state.data.answer]
                  ).map((line, i) => (
                    <p
                      key={i}
                      className="text-sm text-[#1B2D21] break-words leading-snug"
                    >
                      {line}
                    </p>
                  ))}
                </div>
              </div>
            )}
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {/* Input bar pinned at bottom */}
      <div
        className="shrink-0 px-4 pt-3 bg-[#FAF7EE] border-t border-[#E3DEC3] flex items-center gap-2 min-w-0"
        style={{ paddingBottom: "max(1rem, env(safe-area-inset-bottom))" }}
      >
        <input
          ref={inputRef}
          type="text"
          value={questionInput}
          onChange={(e) => setQuestionInput(e.target.value)}
          onKeyDown={handleInputKeyDown}
          placeholder="Ask a question about this advice"
          maxLength={200}
          aria-label="Ask a question about this advice"
          className="flex-1 min-w-0 min-h-[56px] px-4 py-3 rounded-2xl bg-white border border-[#E3DEC3] text-[#1B2D21] placeholder-[#5F6E62] text-base focus:outline-none focus:ring-2 focus:ring-[#235334]"
        />
        <button
          type="button"
          onClick={handleSend}
          disabled={!questionInput.trim() || isLoading}
          aria-label="Send question"
          className={`min-w-[56px] min-h-[56px] w-14 h-14 shrink-0 flex items-center justify-center rounded-2xl border transition-all ${
            !questionInput.trim() || isLoading
              ? "bg-[#EFEAD8] text-[#5F6E62] border-[#D1CAAD] cursor-not-allowed"
              : "bg-[#235334] hover:bg-[#1A3E27] active:scale-95 text-[#FAF7EE] border-transparent cursor-pointer shadow-sm"
          }`}
        >
          <SendIcon className="w-5 h-5 shrink-0" />
        </button>
      </div>
    </div>
  );

  return createPortal(panelContent, document.body);
}
