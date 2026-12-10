"use client";

import { useEffect, useRef } from "react";
import { useTranslations } from "next-intl";
import { AlertIcon, SpeakerIcon, StopIcon } from "./icons";
import { SpeechLanguage, trimSpeechText, useSpeech } from "../lib/useSpeech";

interface SpeakerButtonProps {
  text: string;
  language: SpeechLanguage;
  /** Optional value whose change stops active playback (e.g. alert read state). */
  stopSignal?: unknown;
  /** Stop click/pointer propagation when placed near a clickable card. */
  stopPropagation?: boolean;
}

export default function SpeakerButton({
  text,
  language,
  stopSignal,
  stopPropagation = false,
}: SpeakerButtonProps) {
  const tRoot = useTranslations();
  const tAdvice = useTranslations("advice");
  const { state, speak, stop } = useSpeech();
  const prevSignalRef = useRef(stopSignal);

  useEffect(() => {
    stop();
  }, [language, stop]);

  useEffect(() => {
    if (prevSignalRef.current !== stopSignal) {
      prevSignalRef.current = stopSignal;
      stop();
    }
  }, [stopSignal, stop]);

  useEffect(() => {
    return () => {
      stop();
    };
  }, [stop]);

  const speechText = trimSpeechText(text);

  const ariaLabel =
    state.status === "loading"
      ? tAdvice("voice.loadingAria")
      : state.status === "playing"
      ? tAdvice("voice.stopAria")
      : tRoot("speakerAria");

  return (
    <div className="flex flex-col items-end gap-1.5 shrink-0 min-w-0">
      <button
        type="button"
        onClick={(e) => {
          if (stopPropagation) {
            e.preventDefault();
            e.stopPropagation();
          }
          if (state.status === "playing") {
            stop();
          } else if (state.status !== "loading" && speechText) {
            speak(speechText, language);
          }
        }}
        disabled={state.status === "loading" || !speechText}
        aria-label={ariaLabel}
        title={ariaLabel}
        className={`min-w-[56px] min-h-[56px] w-14 h-14 rounded-2xl flex items-center justify-center transition-all shadow-sm shrink-0 border ${
          state.status === "playing"
            ? "bg-[#235334] text-[#FAF7EE] border-[#235334] cursor-pointer"
            : state.status === "loading"
            ? "bg-[#EFEAD8] text-[#1B2D21] border-[#D1CAAD] cursor-wait"
            : "bg-[#FAF7EE] text-[#235334] hover:bg-[#EFEAD8] active:scale-95 border-[#D1CAAD] cursor-pointer"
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
          className="flex items-center gap-1.5 rounded-2xl bg-[#FAF7EE] border border-[#D1CAAD] px-3 py-1.5 text-xs text-[#1B2D21] max-w-[220px] min-w-0"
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
