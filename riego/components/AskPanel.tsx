"use client";

import { useEffect, useRef, useState, useCallback } from "react";
import { createPortal } from "react-dom";
import { useLocale, useTranslations } from "next-intl";
import { AlertIcon, CloseIcon, MessageCircleIcon, MinimizeIcon, SendIcon, SpeakerIcon, StopIcon } from "./icons";
import { askFieldQuestion, ApiError } from "../lib/api";
import { FieldAnswer } from "../lib/types";
import { useSpeech, SpeechLanguage } from "../lib/useSpeech";

function resolveAnswerLines(data: FieldAnswer): string[] {
  const enLines = data.lines && data.lines.length > 0 ? data.lines : [data.answer];
  const hasTranslatedAnswer =
    typeof data.answer_translated === "string" &&
    data.answer_translated.trim().length > 0;
  const hasTranslatedLines =
    Array.isArray(data.lines_translated) &&
    data.lines_translated.length === enLines.length &&
    data.lines_translated.every((l) => typeof l === "string" && l.trim().length > 0);

  if (hasTranslatedAnswer && hasTranslatedLines) {
    return data.lines_translated!;
  }
  return enLines;
}

function AnswerSpeakerButton({
  text,
  language,
}: {
  text: string;
  language: SpeechLanguage;
}) {
  const tRoot = useTranslations();
  const tAdvice = useTranslations("advice");
  const { state, speak, stop } = useSpeech();

  useEffect(() => {
    stop();
  }, [language, stop]);

  useEffect(() => {
    return () => {
      stop();
    };
  }, [stop]);

  return (
    <div className="flex flex-col gap-2 min-w-0">
      <button
        type="button"
        onClick={() => {
          if (state.status === "playing") {
            stop();
          } else if (state.status !== "loading") {
            speak(text, language);
          }
        }}
        disabled={state.status === "loading"}
        aria-label={
          state.status === "loading"
            ? tAdvice("voice.loadingAria")
            : state.status === "playing"
            ? tAdvice("voice.stopAria")
            : tRoot("speakerAria")
        }
        title={
          state.status === "loading"
            ? tAdvice("voice.loadingAria")
            : state.status === "playing"
            ? tAdvice("voice.stopAria")
            : tRoot("speakerAria")
        }
        className={`self-start min-w-[56px] min-h-[56px] w-14 h-14 rounded-2xl flex items-center justify-center transition-all shadow-sm shrink-0 border ${
          state.status === "playing"
            ? "bg-[#235334] text-[#FAF7EE] border-[#235334] cursor-pointer"
            : state.status === "loading"
            ? "bg-[#EFEAD8] text-[#1B2D21] border-[#D1CAAD] cursor-wait"
            : "bg-[#EFEAD8] text-[#1B2D21] hover:bg-[#E3DEC3] active:scale-95 border-[#D1CAAD] cursor-pointer"
        }`}
      >
        {state.status === "loading" ? (
          <span
            className="w-5 h-5 rounded-full border-2 border-current border-t-transparent animate-spin motion-reduce:animate-none"
            aria-hidden="true"
          />
        ) : state.status === "playing" ? (
          <StopIcon className="w-6 h-6" />
        ) : (
          <SpeakerIcon className="w-6 h-6" />
        )}
      </button>

      {state.status === "error" && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-2xl bg-[#FAF7EE] border border-[#E3DEC3] px-3 py-2 text-xs text-[#1B2D21] min-w-0"
        >
          <AlertIcon className="w-4 h-4 shrink-0 text-[#B45309]" />
          <span className="break-words">
            {state.code === "offline"
              ? tAdvice("voice.offline")
              : state.code === "limit"
              ? tAdvice("voice.limit")
              : tAdvice("voice.unavailable")}
          </span>
        </div>
      )}
    </div>
  );
}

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
  restoreSignal?: number;
}

export default function AskPanel({
  fieldId,
  fieldName,
  headline,
  onClose,
  triggerRef,
  restoreSignal,
}: AskPanelProps) {
  const t = useTranslations("ask");
  const locale = useLocale();
  const speechLang: SpeechLanguage = locale === "hi" || locale === "kn" ? locale : "en";
  const [chatEntries, setChatEntries] = useState<ChatEntry[]>([]);
  const [questionInput, setQuestionInput] = useState("");
  const [isLoading, setIsLoading] = useState(false);
  const [isMinimised, setIsMinimised] = useState(false);
  const [isDesktop, setIsDesktop] = useState(false);
  const [mounted, setMounted] = useState(false);

  const activeReqId = useRef(0);
  const entryCounter = useRef(0);
  const dialogRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);
  const bottomRef = useRef<HTMLDivElement>(null);
  const isClosingRef = useRef(false);
  const closedByPopStateRef = useRef(false);

  // Restore from minimised if parent signals re-open on the same field
  useEffect(() => {
    if (restoreSignal !== undefined) {
      setIsMinimised(false);
    }
  }, [restoreSignal]);

  // Mount & responsive breakpoint listener (md = 768px)
  useEffect(() => {
    setMounted(true);
    const mq = window.matchMedia("(min-width: 768px)");
    const update = () => setIsDesktop(mq.matches);
    update();
    mq.addEventListener("change", update);
    return () => mq.removeEventListener("change", update);
  }, []);

  const showMinimised = isDesktop && isMinimised;

  // handleClose: guards against double-close
  const handleClose = useCallback(() => {
    if (isClosingRef.current) return;
    isClosingRef.current = true;
    onClose();
  }, [onClose]);

  // Mobile-only: scroll lock + history Back-button handling
  useEffect(() => {
    if (!mounted || isDesktop) return;

    const originalOverflow = document.body.style.overflow;
    document.body.style.overflow = "hidden";

    history.pushState({ askPanel: true }, "");

    const handlePopState = () => {
      closedByPopStateRef.current = true;
      handleClose();
    };
    window.addEventListener("popstate", handlePopState);

    return () => {
      document.body.style.overflow = originalOverflow;
      window.removeEventListener("popstate", handlePopState);
      if (!closedByPopStateRef.current && history.state?.askPanel) {
        history.back();
      }
    };
  }, [mounted, isDesktop, handleClose]);

  // Keyboard handling: Escape always closes; Tab focus trap on mobile only
  useEffect(() => {
    if (!mounted) return;

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        e.preventDefault();
        handleClose();
        return;
      }
      if (!isDesktop && e.key === "Tab" && dialogRef.current) {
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
    return () => window.removeEventListener("keydown", handleKeyDown);
  }, [mounted, isDesktop, handleClose]);

  // Cancel in-flight requests and restore focus on unmount
  useEffect(() => {
    const prevActive = document.activeElement as HTMLElement | null;
    const triggerEl = triggerRef?.current;
    return () => {
      activeReqId.current += 1;
      const target = triggerEl ?? prevActive;
      if (target && target.isConnected && typeof target.focus === "function") {
        target.focus();
      }
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // Scroll to bottom when new entries arrive or when restored
  useEffect(() => {
    if (!showMinimised) {
      bottomRef.current?.scrollIntoView({ behavior: "smooth" });
    }
  }, [chatEntries, showMinimised]);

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
      const data = await askFieldQuestion(fieldId, q, speechLang);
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

  if (showMinimised) {
    return createPortal(
      <button
        type="button"
        onClick={() => setIsMinimised(false)}
        aria-label={t("askButton")}
        className="fixed bottom-6 right-6 z-[9999] inline-flex items-center gap-2.5 min-h-[56px] min-w-[56px] px-5 py-3 rounded-full bg-[#235334] hover:bg-[#1A3E27] active:scale-95 text-[#FAF7EE] font-semibold text-sm shadow-xl border border-white/15 cursor-pointer transition-all"
      >
        <MessageCircleIcon className="w-5 h-5 shrink-0" />
        <span>{t("askButton")}</span>
      </button>,
      document.body
    );
  }

  const panelContent = (
    <div
      className={
        isDesktop
          ? "fixed bottom-6 right-6 z-[9999] flex flex-col bg-[#FAF7EE] rounded-3xl shadow-2xl border border-[#E3DEC3] overflow-hidden"
          : "fixed inset-0 z-[9999] flex flex-col bg-[#FAF7EE]"
      }
      style={
        isDesktop
          ? { width: "min(400px, calc(100vw - 32px))", height: "min(600px, 80dvh)" }
          : { height: "100dvh" }
      }
      role="dialog"
      aria-modal={isDesktop ? undefined : true}
      aria-label={t("title", { fieldName })}
      ref={dialogRef}
    >
      {/* Header */}
      {isDesktop ? (
        <div className="flex items-start gap-3 px-4 py-3 bg-[#235334] text-[#FAF7EE] shrink-0">
          <div className="flex-1 min-w-0 flex flex-col gap-1 justify-center py-1">
            <p className="text-base font-semibold text-[#FAF7EE] break-words leading-snug">
              {t("title", { fieldName })}
            </p>
            {headline ? (
              <p className="text-sm text-[#FAF7EE]/80 break-words leading-snug">
                {headline}
              </p>
            ) : null}
          </div>
          <div className="flex items-center gap-2 shrink-0">
            <button
              type="button"
              onClick={() => setIsMinimised(true)}
              aria-label={t("minimiseAria")}
              className="min-w-[56px] min-h-[56px] w-14 h-14 shrink-0 flex items-center justify-center rounded-2xl bg-white/10 hover:bg-white/20 active:scale-95 transition-all border border-white/15 cursor-pointer text-[#FAF7EE]"
            >
              <MinimizeIcon className="w-5 h-5" />
            </button>
            <button
              type="button"
              onClick={handleClose}
              aria-label={t("closeAria")}
              className="min-w-[56px] min-h-[56px] w-14 h-14 shrink-0 flex items-center justify-center rounded-2xl bg-white/10 hover:bg-white/20 active:scale-95 transition-all border border-white/15 cursor-pointer text-[#FAF7EE]"
            >
              <CloseIcon className="w-5 h-5" />
            </button>
          </div>
        </div>
      ) : (
        <div
          className="flex items-start gap-3 px-4 pb-3 border-b border-[#E3DEC3] shrink-0"
          style={{ paddingTop: "max(1rem, env(safe-area-inset-top))" }}
        >
          <button
            type="button"
            onClick={handleClose}
            aria-label={t("closeAria")}
            className="min-w-[56px] min-h-[56px] w-14 h-14 shrink-0 flex items-center justify-center rounded-2xl bg-[#EFEAD8] hover:bg-[#E3DEC3] active:scale-95 transition-all border border-[#D1CAAD] cursor-pointer"
          >
            <CloseIcon className="w-5 h-5 text-[#1B2D21]" />
          </button>
          <div className="flex-1 min-w-0 flex flex-col gap-1 justify-center py-2">
            <p className="text-base font-semibold text-[#1B2D21] break-words leading-snug">
              {t("title", { fieldName })}
            </p>
            {headline ? (
              <p className="text-sm text-[#5F6E62] break-words leading-snug">
                {headline}
              </p>
            ) : null}
          </div>
        </div>
      )}

      {/* Chat area */}
      <div className="flex-1 overflow-y-auto px-4 py-4 flex flex-col gap-4 min-h-0">
        {chatEntries.length === 0 && (
          <p className="text-sm text-[#5F6E62] text-center mt-8">
            {t("emptyPrompt")}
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
                  {t("findingAnswer")}
                </p>
              </div>
            )}
            {entry.state.status === "error" && (
              <div className="self-start max-w-[85%] min-w-0">
                <div className="bg-[#EFEAD8] rounded-3xl px-4 py-3 text-sm text-[#1B2D21] break-words leading-snug border border-[#D1CAAD]">
                  {entry.state.isOffline
                    ? t("errorOffline")
                    : t("errorGeneric")}
                </div>
              </div>
            )}
            {entry.state.status === "success" && (() => {
              const displayLines = resolveAnswerLines(entry.state.data);
              const answerSpeechText = displayLines.join("\n");
              return (
              <div className="self-start max-w-[85%] min-w-0">
                <div className="bg-white rounded-3xl px-4 py-3 flex flex-col gap-2 border border-[#E3DEC3]">
                  <div className="flex flex-col gap-1.5 min-w-0">
                    {displayLines.map((line, i) => (
                      <p
                        key={i}
                        className="text-sm text-[#1B2D21] break-words leading-snug"
                      >
                        {line}
                      </p>
                    ))}
                  </div>
                  <AnswerSpeakerButton
                    text={answerSpeechText}
                    language={speechLang}
                  />
                </div>
              </div>
              );
            })()}
          </div>
        ))}
        <div ref={bottomRef} />
      </div>

      {/* Input bar pinned at bottom */}
      <div
        className="shrink-0 px-4 pt-3 bg-[#FAF7EE] border-t border-[#E3DEC3] flex items-center gap-2 min-w-0"
        style={{
          paddingBottom: isDesktop
            ? "1rem"
            : "max(1rem, env(safe-area-inset-bottom))",
        }}
      >
        <input
          ref={inputRef}
          type="text"
          value={questionInput}
          onChange={(e) => setQuestionInput(e.target.value)}
          onKeyDown={handleInputKeyDown}
          placeholder={t("inputPlaceholder")}
          maxLength={200}
          aria-label={t("inputPlaceholder")}
          className="flex-1 min-w-0 min-h-[56px] px-4 py-3 rounded-2xl bg-white border border-[#E3DEC3] text-[#1B2D21] placeholder-[#5F6E62] text-base focus:outline-none focus:ring-2 focus:ring-[#235334]"
        />
        <button
          type="button"
          onClick={handleSend}
          disabled={!questionInput.trim() || isLoading}
          aria-label={t("sendAria")}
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
