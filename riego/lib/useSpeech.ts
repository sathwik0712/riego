"use client";

import { useCallback, useEffect, useId, useRef, useState } from "react";
import { fetchSpeech, SpeechError, SpeechErrorCode } from "./api";

export type SpeechLanguage = "en" | "hi" | "kn";

export type SpeechState =
  | { status: "idle" }
  | { status: "loading" }
  | { status: "playing" }
  | { status: "error"; code: SpeechErrorCode };

const MAX_SPEECH_CHARS = 400;
const ERROR_DISMISS_MS = 6000;
// Tiny silent WAV used to unlock mobile audio playback synchronously on user tap
const SILENT_WAV_DATA_URI =
  "data:audio/wav;base64,UklGRigAAABXQVZFZm10IBIAAAABAAEARKwAAIhYAQACABAAAABkYXRhAgAAAAEA";

// Module-level in-memory cache (never persisted to localStorage)
const speechCache = new Map<string, { audioBase64: string; mimeType: string }>();

// Module-level shared playback state so only one sound plays at a time across all buttons
let activeAudio: HTMLAudioElement | null = null;
let activeObjectUrl: string | null = null;
let activeOwnerId: string | null = null;
let activeResetCallback: (() => void) | null = null;
let globalRequestId = 0;

/** Clear cached speech audio from memory (called on logout / session clear). */
export function clearSpeechCache(): void {
  speechCache.clear();
}

/** Cut text to at most maxChars at the last full line, sentence, or word boundary. */
export function trimSpeechText(text: string, maxChars = MAX_SPEECH_CHARS): string {
  const cleaned = text.trim();
  if (!cleaned || cleaned.length <= maxChars) {
    return cleaned;
  }

  const slice = cleaned.slice(0, maxChars);

  // Prefer cutting at the last full line
  const lastNewline = slice.lastIndexOf("\n");
  if (lastNewline > 0) {
    const candidate = slice.slice(0, lastNewline).trim();
    if (candidate) return candidate;
  }

  // Next prefer cutting at the last complete sentence ending (. ! ? or Devanagari danda ।)
  const sentenceMatches = [...slice.matchAll(/[.!?।](?=\s|$)/g)];
  if (sentenceMatches.length > 0) {
    const lastMatch = sentenceMatches[sentenceMatches.length - 1];
    const endIdx = (lastMatch.index ?? 0) + 1;
    const candidate = slice.slice(0, endIdx).trim();
    if (candidate) return candidate;
  }

  // Otherwise cut at the last whitespace so we never split a word
  const lastSpace = slice.search(/\s+\S*$/);
  if (lastSpace > 0) {
    const candidate = slice.slice(0, lastSpace).trim();
    if (candidate) return candidate;
  }

  return slice;
}

function releaseGlobalAudio(): void {
  if (activeAudio) {
    activeAudio.onended = null;
    activeAudio.onerror = null;
    try {
      activeAudio.pause();
      activeAudio.removeAttribute("src");
      activeAudio.load();
    } catch {
      // Ignore cleanup errors on detached audio elements
    }
    activeAudio = null;
  }
  if (activeObjectUrl) {
    URL.revokeObjectURL(activeObjectUrl);
    activeObjectUrl = null;
  }
}

function buildAudioSource(
  audioBase64: string,
  mimeType: string
): { url: string; isObjectUrl: boolean } {
  try {
    const binary = atob(audioBase64);
    const bytes = new Uint8Array(binary.length);
    for (let i = 0; i < binary.length; i++) {
      bytes[i] = binary.charCodeAt(i);
    }
    const blob = new Blob([bytes], { type: mimeType });
    return { url: URL.createObjectURL(blob), isObjectUrl: true };
  } catch {
    return { url: `data:${mimeType};base64,${audioBase64}`, isObjectUrl: false };
  }
}

export function useSpeech() {
  const ownerId = useId();
  const [state, setState] = useState<SpeechState>({ status: "idle" });
  const errorTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const clearErrorTimer = useCallback(() => {
    if (errorTimerRef.current !== null) {
      clearTimeout(errorTimerRef.current);
      errorTimerRef.current = null;
    }
  }, []);

  const resetToIdle = useCallback(() => {
    clearErrorTimer();
    setState({ status: "idle" });
  }, [clearErrorTimer]);

  const stop = useCallback(() => {
    if (activeOwnerId === ownerId) {
      globalRequestId += 1;
      releaseGlobalAudio();
      activeOwnerId = null;
      activeResetCallback = null;
    }
    clearErrorTimer();
    setState({ status: "idle" });
  }, [clearErrorTimer, ownerId]);

  const showError = useCallback(
    (code: SpeechErrorCode) => {
      clearErrorTimer();
      if (activeOwnerId === ownerId) {
        releaseGlobalAudio();
        activeOwnerId = null;
        activeResetCallback = null;
      }
      setState({ status: "error", code });
      errorTimerRef.current = setTimeout(() => {
        errorTimerRef.current = null;
        setState((prev) => (prev.status === "error" ? { status: "idle" } : prev));
      }, ERROR_DISMISS_MS);
    },
    [clearErrorTimer, ownerId]
  );

  const playAudio = useCallback(
    async (
      audio: HTMLAudioElement,
      audioBase64: string,
      mimeType: string,
      myRequestId: number
    ) => {
      const { url, isObjectUrl } = buildAudioSource(audioBase64, mimeType);
      if (isObjectUrl) {
        activeObjectUrl = url;
      }

      audio.onended = () => {
        if (globalRequestId !== myRequestId) return;
        releaseGlobalAudio();
        activeOwnerId = null;
        activeResetCallback = null;
        setState({ status: "idle" });
      };

      audio.onerror = () => {
        if (globalRequestId !== myRequestId) return;
        showError("unavailable");
      };

      audio.src = url;
      setState({ status: "playing" });
      await audio.play();
    },
    [showError]
  );

  const speak = useCallback(
    async (text: string, language: SpeechLanguage) => {
      const clipped = trimSpeechText(text, MAX_SPEECH_CHARS);
      if (!clipped) return;

      // Stop any other active speaker button across the app
      if (activeOwnerId && activeOwnerId !== ownerId && activeResetCallback) {
        activeResetCallback();
      }
      globalRequestId += 1;
      const myRequestId = globalRequestId;
      releaseGlobalAudio();
      activeOwnerId = ownerId;
      activeResetCallback = resetToIdle;
      clearErrorTimer();

      const cacheKey = `${language}\0${clipped}`;
      const cached = speechCache.get(cacheKey);

      if (cached) {
        const audio = new Audio();
        activeAudio = audio;
        try {
          await playAudio(audio, cached.audioBase64, cached.mimeType, myRequestId);
        } catch {
          if (globalRequestId === myRequestId) {
            showError("unavailable");
          }
        }
        return;
      }

      // Unlock audio playback synchronously inside the tap handler for mobile browsers
      const audio = new Audio(SILENT_WAV_DATA_URI);
      activeAudio = audio;
      try {
        const unlockPromise = audio.play();
        if (unlockPromise && typeof unlockPromise.catch === "function") {
          unlockPromise.catch(() => {});
        }
      } catch {
        // Ignore unlock errors
      }

      setState({ status: "loading" });

      try {
        const result = await fetchSpeech(clipped, language);
        if (globalRequestId !== myRequestId) return;

        speechCache.set(cacheKey, result);
        audio.pause();
        await playAudio(audio, result.audioBase64, result.mimeType, myRequestId);
      } catch (err: unknown) {
        if (globalRequestId !== myRequestId) return;
        const code: SpeechErrorCode =
          err instanceof SpeechError ? err.code : "unavailable";
        showError(code);
      }
    },
    [clearErrorTimer, ownerId, playAudio, resetToIdle, showError]
  );

  useEffect(() => {
    return () => {
      clearErrorTimer();
      if (activeOwnerId === ownerId) {
        globalRequestId += 1;
        releaseGlobalAudio();
        activeOwnerId = null;
        activeResetCallback = null;
      }
    };
  }, [clearErrorTimer, ownerId]);

  return { state, speak, stop };
}
