"use client";

// AdviceCard: Per-field advice slider
// Shows one advice item at a time (one per field).
// Navigation: visible arrow buttons, dots, "1 of N" counter, left/right keys, touch swipe.
// No looping at ends. No auto-slide. Respects prefers-reduced-motion.
// Steady card height so the page below never jumps.
// Offline: shows last cached advice with "Last updated" banner if usingCache is true.

import { useState, useRef, useCallback, useEffect } from "react";
import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { ClockIcon, DropIcon, SpeakerIcon, StopIcon, AlertIcon, CheckIcon, HelpCircleIcon, HourglassIcon, MessageCircleIcon } from "./icons";
import { AdviceItem, FieldExplanation } from "../lib/types";
import { getFieldExplanation, ApiError } from "../lib/api";
import { getCachedExplanation, setCachedExplanation } from "../lib/cache";
import { useSpeech, SpeechLanguage } from "../lib/useSpeech";

function resolveExplanationText(data: FieldExplanation): {
  headline: string;
  reasons: string[];
} {
  const hasTranslatedHeadline =
    typeof data.headline_translated === "string" &&
    data.headline_translated.trim().length > 0;
  const hasTranslatedReasons =
    Array.isArray(data.reasons_translated) &&
    data.reasons_translated.length === data.reasons.length &&
    data.reasons_translated.every((r) => typeof r === "string" && r.trim().length > 0);

  if (hasTranslatedHeadline && hasTranslatedReasons) {
    return {
      headline: data.headline_translated!,
      reasons: data.reasons_translated!,
    };
  }
  return { headline: data.headline, reasons: data.reasons };
}
import AskPanel from "./AskPanel";

interface AdviceCardProps {
  items: AdviceItem[];
  usingCache?: boolean;
  lastUpdatedLabel?: string;
  onOpenManualReading?: (field: {
    id: number;
    name?: string | null;
    nickname?: string | null;
    crop: string;
  }) => void;
}

// Left chevron icon — inline so no extra file needed
function ChevronLeftIcon({ className = "w-6 h-6" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.5} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <polyline points="15 18 9 12 15 6" />
    </svg>
  );
}

function ChevronRightIcon({ className = "w-6 h-6" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth={2.5} strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
      <polyline points="9 18 15 12 9 6" />
    </svg>
  );
}

export default function AdviceCard({
  items,
  usingCache = false,
  lastUpdatedLabel,
  onOpenManualReading,
}: AdviceCardProps) {
  const t = useTranslations();
  const tAdvice = useTranslations("advice");
  const locale = useLocale();
  const speechLang: SpeechLanguage = locale === "hi" || locale === "kn" ? locale : "en";
  const [index, setIndex] = useState(0);
  const { state: speechState, speak, stop: stopSpeech } = useSpeech();
  const {
    state: explainSpeechState,
    speak: speakExplain,
    stop: stopExplainSpeech,
  } = useSpeech();
  const explainReqId = useRef(0);

  // Explanation state — memory only, never cached, cleared when slide changes
  type ExplainState =
    | { status: "idle" }
    | { status: "loading" }
    | { status: "success"; data: FieldExplanation }
    | { status: "error"; isOffline: boolean };

  const [explainState, setExplainState] = useState<ExplainState>({ status: "idle" });
  const [showExplain, setShowExplain] = useState(false);

  // Ask panel state — belongs to the field it was opened for
  interface AskSession {
    fieldId: number;
    fieldName: string;
    headline: string;
    openToken: number;
  }
  const [askSession, setAskSession] = useState<AskSession | null>(null);
  const askOpenCounter = useRef(0);
  const askButtonRef = useRef<HTMLButtonElement | null>(null);

  // Touch swipe state
  const touchStartX = useRef<number | null>(null);

  // Clamp index whenever items length changes
  useEffect(() => {
    setIndex((prev) => Math.min(prev, Math.max(0, items.length - 1)));
  }, [items.length]);

  const goTo = useCallback(
    (next: number) => {
      if (next < 0 || next >= items.length) return;
      setIndex(next);
    },
    [items.length]
  );

  // Keyboard navigation
  useEffect(() => {
    function handleKey(e: KeyboardEvent) {
      // Only when no input is focused
      if (
        document.activeElement &&
        ["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement.tagName)
      )
        return;
      if (e.key === "ArrowLeft") goTo(index - 1);
      if (e.key === "ArrowRight") goTo(index + 1);
    }
    window.addEventListener("keydown", handleKey);
    return () => window.removeEventListener("keydown", handleKey);
  }, [index, goTo]);

  // Fetch explanation from API (memory-cached per field + language, cleared on logout)
  const fetchExplain = useCallback(
    async (fieldId: number, lang: SpeechLanguage) => {
      const cached = getCachedExplanation(fieldId, lang);
      if (cached) {
        setExplainState({ status: "success", data: cached });
        return;
      }

      const reqId = ++explainReqId.current;
      setExplainState({ status: "loading" });
      try {
        const data = await getFieldExplanation(fieldId, lang);
        if (explainReqId.current !== reqId) return;
        setCachedExplanation(fieldId, lang, data);
        setExplainState({ status: "success", data });
      } catch (err: unknown) {
        if (explainReqId.current !== reqId) return;
        const isOffline = err instanceof ApiError && err.status === 0;
        setExplainState({ status: "error", isOffline });
      }
    },
    []
  );

  // Clear explanation state and stop speech whenever the visible slide changes
  useEffect(() => {
    explainReqId.current += 1;
    setExplainState({ status: "idle" });
    setShowExplain(false);
    stopSpeech();
    stopExplainSpeech();
  }, [index, stopSpeech, stopExplainSpeech]);

  // Stop speech and refresh open explanation when language changes
  useEffect(() => {
    stopSpeech();
    stopExplainSpeech();
    const currentItem = items[index];
    let cancelled = false;
    if (showExplain && currentItem) {
      Promise.resolve().then(() => {
        if (!cancelled) {
          fetchExplain(currentItem.fieldId, speechLang);
        }
      });
    } else {
      explainReqId.current += 1;
      Promise.resolve().then(() => {
        if (!cancelled) {
          setExplainState({ status: "idle" });
        }
      });
    }
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [speechLang]);

  // Stop speech when the card unmounts or page is left
  useEffect(() => {
    return () => {
      stopSpeech();
      stopExplainSpeech();
    };
  }, [stopSpeech, stopExplainSpeech]);

  // Toggle Why? / Hide
  const handleWhyClick = (fieldId: number) => {
    if (showExplain) {
      setShowExplain(false);
      stopExplainSpeech();
      return;
    }
    setShowExplain(true);
    fetchExplain(fieldId, speechLang);
  };

  // Touch handlers
  const handleTouchStart = (e: React.TouchEvent) => {
    touchStartX.current = e.touches[0]?.clientX ?? null;
  };
  const handleTouchEnd = (e: React.TouchEvent) => {
    if (touchStartX.current === null) return;
    const dx = (e.changedTouches[0]?.clientX ?? 0) - touchStartX.current;
    touchStartX.current = null;
    if (Math.abs(dx) < 40) return; // ignore tiny swipes
    if (dx < 0) goTo(index + 1); // swipe left → next
    else goTo(index - 1);         // swipe right → previous
  };

  // Edge case: no items at all
  if (items.length === 0) {
    return (
      <section
        aria-label={tAdvice("ariaLabel")}
        className="relative w-full h-full flex flex-col justify-center bg-[#1A3E27] text-[#FAF7EE] rounded-3xl p-5 sm:p-6 shadow-sm border border-[#2D6A4F] overflow-hidden"
        style={{ background: "linear-gradient(135deg, #1A3E27 60%, #0F2D1A 100%)", isolation: "isolate" }}
      >
        <div className="absolute -top-6 -right-6 w-32 h-32 lg:w-40 lg:h-40 bg-[#2D6A4F]/40 rounded-full blur-xl pointer-events-none" aria-hidden="true" />
        <div className="flex flex-col gap-2 relative z-10">
          <div className="flex items-center gap-2">
            <DropIcon className="w-6 h-6 text-[#A3E635]" />
            <span className="text-sm font-bold uppercase tracking-wider text-[#A3E635] bg-[#0E2818] px-3 py-1 rounded-full border border-[#2D6A4F]">
              {t("adviceHeader")}
            </span>
          </div>
          <p className="text-xl sm:text-2xl lg:text-3xl font-bold leading-snug text-white mt-2">
            {tAdvice("loadingRecommendations")}
          </p>
        </div>
      </section>
    );
  }

  const item = items[index];
  const single = items.length <= 1;
  const canPrev = index > 0;
  const canNext = index < items.length - 1;

  return (
    <>
    <section
      aria-label={tAdvice("ariaLabel")}
      className="relative w-full h-full flex flex-col bg-[#1A3E27] text-[#FAF7EE] rounded-3xl shadow-sm border border-[#2D6A4F] overflow-hidden min-w-0"
      style={{ background: "linear-gradient(135deg, #1A3E27 60%, #0F2D1A 100%)", isolation: "isolate", minHeight: "220px" }}
      onTouchStart={handleTouchStart}
      onTouchEnd={handleTouchEnd}
    >
      {/* Decorative blurred circle */}
      <div
        className="absolute -top-6 -right-6 w-32 h-32 lg:w-40 lg:h-40 bg-[#2D6A4F]/40 rounded-full blur-xl pointer-events-none"
        aria-hidden="true"
      />

      {/* Faint decorative drop icon, desktop only */}
      <div
        className="hidden lg:block absolute bottom-2 right-4 opacity-10 pointer-events-none select-none"
        aria-hidden="true"
      >
        <DropIcon className="w-24 h-24 text-white" />
      </div>

      {/* Offline cache notice */}
      {usingCache && (
        <div className="relative z-10 mx-5 mt-4 flex items-center gap-2 bg-white/10 rounded-2xl px-3 py-2 text-xs text-[#FAF7EE]/80 border border-white/15">
          <ClockIcon className="w-4 h-4 shrink-0 text-[#FAF7EE]/70" />
          <span>{tAdvice("lastUpdated", { time: lastUpdatedLabel || tAdvice("recently") })}</span>
        </div>
      )}

      {/* Main content — flex-1 so height is shared evenly */}
      <div className="relative z-10 flex flex-col flex-1 p-5 sm:p-6 gap-4 min-w-0 w-full">
        {/* Header: badge + field name + counter + speaker */}
        <div className="flex items-start justify-between gap-3">
          <div className="flex flex-col gap-1 flex-1 min-w-0">
            <div className="flex items-center gap-2 flex-wrap">
              <DropIcon className="w-5 h-5 text-[#A3E635] shrink-0" />
              <span className="text-xs font-bold uppercase tracking-wider text-[#A3E635] bg-[#0E2818] px-3 py-1 rounded-full border border-[#2D6A4F] shrink-0">
                {t("adviceHeader")}
              </span>
              {!single && (
                <span
                  aria-live="polite"
                  aria-atomic="true"
                  className="text-xs font-semibold text-[#FAF7EE]/60 ml-1 shrink-0"
                >
                  {tAdvice("counter", { current: index + 1, total: items.length })}
                </span>
              )}
            </div>
            <p className="text-sm font-semibold text-[#A3E635]/80 truncate mt-0.5">
              {item.fieldName}
            </p>
          </div>

          {/* Speaker button */}
          <button
            type="button"
            onClick={() => {
              if (speechState.status === "playing") {
                stopSpeech();
              } else if (speechState.status !== "loading") {
                speak(item.sentence, speechLang);
              }
            }}
            disabled={speechState.status === "loading"}
            aria-label={
              speechState.status === "loading"
                ? tAdvice("voice.loadingAria")
                : speechState.status === "playing"
                ? tAdvice("voice.stopAria")
                : t("speakerAria")
            }
            title={
              speechState.status === "loading"
                ? tAdvice("voice.loadingAria")
                : speechState.status === "playing"
                ? tAdvice("voice.stopAria")
                : t("speakerAria")
            }
            className={`min-w-[56px] min-h-[56px] w-14 h-14 rounded-2xl flex items-center justify-center transition-all shadow-sm shrink-0 border ${
              speechState.status === "playing"
                ? "bg-[#A3E635] text-[#0E2818] scale-105 border-white cursor-pointer"
                : speechState.status === "loading"
                ? "bg-[#2D6A4F]/80 text-white border-[#459C72] cursor-wait"
                : "bg-[#2D6A4F] text-white hover:bg-[#3D8B65] active:scale-95 border-[#459C72] cursor-pointer"
            }`}
          >
            {speechState.status === "loading" ? (
              <span
                className="w-5 h-5 rounded-full border-2 border-current border-t-transparent animate-spin motion-reduce:animate-none"
                aria-hidden="true"
              />
            ) : speechState.status === "playing" ? (
              <StopIcon className="w-6 h-6" />
            ) : (
              <SpeakerIcon className="w-6 h-6" />
            )}
          </button>
        </div>

        {/* Voice error message */}
        {speechState.status === "error" && (
          <div
            role="status"
            className="flex items-center gap-2 rounded-2xl bg-white/10 border border-white/20 px-3 py-2 text-xs text-[#FAF7EE] min-w-0"
          >
            <AlertIcon className="w-4 h-4 shrink-0 text-[#FCD34D]" />
            <span className="break-words">
              {speechState.code === "offline"
                ? tAdvice("voice.offline")
                : speechState.code === "limit"
                ? tAdvice("voice.limit")
                : tAdvice("voice.unavailable")}
            </span>
          </div>
        )}

        {/* Advice sentence */}
        <div className="flex-1 flex flex-col justify-center gap-3 min-w-0 w-full">
          <div className="flex items-start gap-3">
            {/* Kind-specific icon */}
            <div className="w-10 h-10 rounded-xl bg-white/10 flex items-center justify-center shrink-0 mt-0.5 border border-white/15">
              {item.kind === "done" ? (
                <CheckIcon className="w-5 h-5 text-[#A3E635]" />
              ) : item.kind === "water" ? (
                <DropIcon className="w-5 h-5 text-[#A3E635]" />
              ) : item.kind === "needs_reading" ? (
                <ClockIcon className="w-5 h-5 text-[#FCD34D]" />
              ) : (
                <DropIcon className="w-5 h-5 text-[#A3E635]" />
              )}
            </div>
            <div className="flex-1 min-w-0">
              <p className="text-lg sm:text-xl lg:text-2xl font-bold leading-snug text-white break-words">
                {item.sentence}
              </p>
            </div>
          </div>

          {/* Action buttons — per kind */}
          {item.kind === "water" && item.moreCount && item.moreCount > 0 ? (
            <Link
              href="/plan"
              className="self-start inline-flex items-center justify-center min-h-[44px] px-4 py-2 rounded-full bg-[#A3E635] text-[#0E2818] font-bold text-xs uppercase tracking-wider hover:bg-[#8CD321] active:scale-95 transition-all shadow-sm border border-white/20"
              aria-label={tAdvice("moreSessionsAria", { count: item.moreCount })}
            >
              {tAdvice("moreBadge", { count: item.moreCount })}
            </Link>
          ) : item.kind === "needs_reading" && item.readingField && onOpenManualReading ? (
            <button
              type="button"
              onClick={() => onOpenManualReading(item.readingField!)}
              className="self-start inline-flex items-center justify-center min-h-[56px] px-6 py-3 rounded-2xl bg-[#A3E635] hover:bg-[#8CD321] active:scale-95 text-[#0E2818] font-bold text-sm shadow-sm transition-all cursor-pointer border border-white/20 max-w-full"
            >
              <span className="truncate">{tAdvice("enterSoilReading")}</span>
            </button>
          ) : null}

          {/* Why? / Hide toggle button — always visible */}
          <button
            type="button"
            onClick={() => handleWhyClick(item.fieldId)}
            aria-expanded={showExplain}
            aria-controls={`explain-panel-${item.fieldId}`}
            className="self-start inline-flex items-center gap-2 min-h-[56px] px-5 py-3 rounded-2xl bg-white/10 hover:bg-white/20 active:scale-95 text-[#FAF7EE] font-semibold text-sm transition-all border border-white/15 cursor-pointer max-w-full"
          >
            <HelpCircleIcon className="w-5 h-5 shrink-0" />
            <span>{showExplain ? tAdvice("hide") : tAdvice("why")}</span>
          </button>

          {/* Explanation panel */}
          {showExplain && (
            <div
              id={`explain-panel-${item.fieldId}`}
              className="rounded-2xl bg-white/10 border border-white/15 p-4 flex flex-col gap-3 w-full min-w-0 overflow-hidden"
            >
              {explainState.status === "loading" && (
                <p className="text-sm text-[#FAF7EE]/70 break-words">{tAdvice("loadingExplanation")}</p>
              )}
              {explainState.status === "error" && (
                <div className="flex flex-col gap-2 min-w-0">
                  <p className="text-sm text-[#FAF7EE]/80 break-words">
                    {explainState.isOffline
                      ? tAdvice("errorOffline")
                      : tAdvice("errorGeneric")}
                  </p>
                  {!explainState.isOffline && (
                    <button
                      type="button"
                      onClick={() => fetchExplain(item.fieldId, speechLang)}
                      className="self-start min-h-[44px] px-4 py-2 rounded-xl bg-[#235334] text-[#FAF7EE] font-semibold text-sm hover:bg-[#1A3E27] active:scale-95 transition-all cursor-pointer border border-white/20"
                    >
                      {tAdvice("tryAgain")}
                    </button>
                  )}
                </div>
              )}
              {explainState.status === "success" && (() => {
                const { headline: explainHeadline, reasons: explainReasons } =
                  resolveExplanationText(explainState.data);
                const explainSpeechText = [explainHeadline, ...explainReasons]
                  .filter(Boolean)
                  .join("\n");

                return (
                <div className="flex flex-col gap-3 min-w-0">
                  {/* Action indicator + speaker button */}
                  <div className="flex items-center justify-between gap-3">
                    <div className="flex items-center gap-2 min-w-0">
                      {explainState.data.action === "water" ? (
                        <DropIcon className="w-5 h-5 text-[#A3E635] shrink-0" aria-hidden="true" />
                      ) : explainState.data.action === "wait" ? (
                        <HourglassIcon className="w-5 h-5 text-[#FCD34D] shrink-0" aria-hidden="true" />
                      ) : (
                        <CheckIcon className="w-5 h-5 text-[#60A5FA] shrink-0" aria-hidden="true" />
                      )}
                      <span className="text-sm font-bold uppercase tracking-wide text-[#FAF7EE]">
                        {explainState.data.action === "water"
                          ? tAdvice("actionWater")
                          : explainState.data.action === "wait"
                          ? tAdvice("actionWait")
                          : tAdvice("actionCheck")}
                      </span>
                    </div>

                    <button
                      type="button"
                      onClick={() => {
                        if (explainSpeechState.status === "playing") {
                          stopExplainSpeech();
                        } else if (explainSpeechState.status !== "loading") {
                          speakExplain(explainSpeechText, speechLang);
                        }
                      }}
                      disabled={explainSpeechState.status === "loading"}
                      aria-label={
                        explainSpeechState.status === "loading"
                          ? tAdvice("voice.loadingAria")
                          : explainSpeechState.status === "playing"
                          ? tAdvice("voice.stopAria")
                          : t("speakerAria")
                      }
                      title={
                        explainSpeechState.status === "loading"
                          ? tAdvice("voice.loadingAria")
                          : explainSpeechState.status === "playing"
                          ? tAdvice("voice.stopAria")
                          : t("speakerAria")
                      }
                      className={`min-w-[56px] min-h-[56px] w-14 h-14 rounded-2xl flex items-center justify-center transition-all shadow-sm shrink-0 border ${
                        explainSpeechState.status === "playing"
                          ? "bg-[#A3E635] text-[#0E2818] scale-105 border-white cursor-pointer"
                          : explainSpeechState.status === "loading"
                          ? "bg-[#2D6A4F]/80 text-white border-[#459C72] cursor-wait"
                          : "bg-[#2D6A4F] text-white hover:bg-[#3D8B65] active:scale-95 border-[#459C72] cursor-pointer"
                      }`}
                    >
                      {explainSpeechState.status === "loading" ? (
                        <span
                          className="w-5 h-5 rounded-full border-2 border-current border-t-transparent animate-spin motion-reduce:animate-none"
                          aria-hidden="true"
                        />
                      ) : explainSpeechState.status === "playing" ? (
                        <StopIcon className="w-6 h-6" />
                      ) : (
                        <SpeakerIcon className="w-6 h-6" />
                      )}
                    </button>
                  </div>

                  {explainSpeechState.status === "error" && (
                    <div
                      role="status"
                      className="flex items-center gap-2 rounded-2xl bg-white/10 border border-white/20 px-3 py-2 text-xs text-[#FAF7EE] min-w-0"
                    >
                      <AlertIcon className="w-4 h-4 shrink-0 text-[#FCD34D]" />
                      <span className="break-words">
                        {explainSpeechState.code === "offline"
                          ? tAdvice("voice.offline")
                          : explainSpeechState.code === "limit"
                          ? tAdvice("voice.limit")
                          : tAdvice("voice.unavailable")}
                      </span>
                    </div>
                  )}

                  {/* Headline */}
                  <p className="text-base font-semibold text-white leading-snug break-words">
                    {explainHeadline}
                  </p>
                  {/* Reasons */}
                  {explainReasons.length > 0 && (
                    <ul className="flex flex-col gap-1.5 min-w-0">
                      {explainReasons.map((r, i) => (
                        <li key={i} className="text-sm text-[#FAF7EE]/80 leading-snug break-words">
                          {r}
                        </li>
                      ))}
                    </ul>
                  )}

                  {/* Ask a question button — shows only when explanation has loaded */}
                  <button
                    ref={askButtonRef}
                    type="button"
                    onClick={() =>
                      setAskSession({
                        fieldId: item.fieldId,
                        fieldName: item.fieldName,
                        headline: explainHeadline,
                        openToken: ++askOpenCounter.current,
                      })
                    }
                    className="self-start inline-flex items-center gap-2 min-h-[56px] px-5 py-3 rounded-2xl bg-white/10 hover:bg-white/20 active:scale-95 text-[#FAF7EE] font-semibold text-sm transition-all border border-white/15 cursor-pointer max-w-full"
                  >
                    <MessageCircleIcon className="w-5 h-5 shrink-0" />
                    <span>{tAdvice("askQuestion")}</span>
                  </button>
                </div>
                );
              })()}
            </div>
          )}
        </div>

        {/* Footer: arrows + dots (hidden when single item) */}
        {!single && (
          <div className="flex items-center justify-between gap-2 pt-1 border-t border-white/10 w-full min-w-0">
            {/* Previous arrow */}
            <button
              type="button"
              onClick={() => goTo(index - 1)}
              disabled={!canPrev}
              aria-label={tAdvice("previousAria")}
              className={`min-w-[56px] min-h-[56px] w-14 h-14 shrink-0 flex items-center justify-center rounded-2xl border transition-all ${
                canPrev
                  ? "bg-[#2D6A4F] text-white hover:bg-[#3D8B65] active:scale-95 border-[#459C72] cursor-pointer"
                  : "bg-white/5 text-white/20 border-white/10 cursor-not-allowed"
              }`}
            >
              <ChevronLeftIcon className="w-5 h-5" />
            </button>

            {/* Dot indicators — only show for 5 fields or fewer */}
            {items.length <= 5 && (
              <div className="flex items-center gap-1.5 shrink-0" role="tablist" aria-label={tAdvice("itemsAria")}>
                {items.map((_, i) => (
                  <button
                    key={i}
                    type="button"
                    role="tab"
                    aria-selected={i === index}
                    aria-label={tAdvice("itemAria", { current: i + 1, total: items.length })}
                    onClick={() => goTo(i)}
                    className={`rounded-full transition-all duration-150 motion-reduce:transition-none cursor-pointer ${
                      i === index
                        ? "w-4 h-2.5 bg-[#A3E635]"
                        : "w-2.5 h-2.5 bg-white/30 hover:bg-white/50"
                    }`}
                  />
                ))}
              </div>
            )}

            {/* Next arrow */}
            <button
              type="button"
              onClick={() => goTo(index + 1)}
              disabled={!canNext}
              aria-label={tAdvice("nextAria")}
              className={`min-w-[56px] min-h-[56px] w-14 h-14 shrink-0 flex items-center justify-center rounded-2xl border transition-all ${
                canNext
                  ? "bg-[#2D6A4F] text-white hover:bg-[#3D8B65] active:scale-95 border-[#459C72] cursor-pointer"
                  : "bg-white/5 text-white/20 border-white/10 cursor-not-allowed"
              }`}
            >
              <ChevronRightIcon className="w-5 h-5" />
            </button>
          </div>
        )}
      </div>
    </section>
      {askSession && (
        <AskPanel
          key={askSession.fieldId}
          fieldId={askSession.fieldId}
          fieldName={askSession.fieldName}
          headline={askSession.headline}
          restoreSignal={askSession.openToken}
          onClose={() => setAskSession(null)}
          triggerRef={askButtonRef}
        />
      )}
    </>
  );
}
