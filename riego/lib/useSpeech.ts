"use client";

import { useCallback, useEffect, useRef, useState } from "react";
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

/** Clear cached speech audio from memory (called on logout / session clear). */
export function clearSpeechCache(): void {
  speechCache.clear();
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
  const [state, setState] = useState<SpeechState>({ status: "idle" });
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const objectUrlRef = useRef<string | null>(null);
  const requestIdRef = useRef(0);
  const errorTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  const revokeObjectUrl = useCallback(() => {
    if (objectUrlRef.current) {
      URL.revokeObjectURL(objectUrlRef.current);
      objectUrlRef.current = null;
    }
  }, []);

  const clearErrorTimer = useCallback(() => {
    if (errorTimerRef.current !== null) {
      clearTimeout(errorTimerRef.current);
      errorTimerRef.current = null;
    }
  }, []);

  const cleanupAudio = useCallback(() => {
    const currentAudio = audioRef.current;
    if (currentAudio) {
      currentAudio.onended = null;
      currentAudio.onerror = null;
      try {
        currentAudio.pause();
        currentAudio.removeAttribute("src");
        currentAudio.load();
      } catch {
        // Ignore cleanup errors on detached audio elements
      }
      audioRef.current = null;
    }
    revokeObjectUrl();
  }, [revokeObjectUrl]);

  const stop = useCallback(() => {
    requestIdRef.current += 1;
    clearErrorTimer();
    cleanupAudio();
    setState({ status: "idle" });
  }, [clearErrorTimer, cleanupAudio]);

  const showError = useCallback(
    (code: SpeechErrorCode) => {
      clearErrorTimer();
      cleanupAudio();
      setState({ status: "error", code });
      errorTimerRef.current = setTimeout(() => {
        errorTimerRef.current = null;
        setState((prev) => (prev.status === "error" ? { status: "idle" } : prev));
      }, ERROR_DISMISS_MS);
    },
    [cleanupAudio, clearErrorTimer]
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
        objectUrlRef.current = url;
      }

      audio.onended = () => {
        if (requestIdRef.current !== myRequestId) return;
        cleanupAudio();
        setState({ status: "idle" });
      };

      audio.onerror = () => {
        if (requestIdRef.current !== myRequestId) return;
        showError("unavailable");
      };

      audio.src = url;
      setState({ status: "playing" });
      await audio.play();
    },
    [cleanupAudio, showError]
  );

  const speak = useCallback(
    async (text: string, language: SpeechLanguage) => {
      const clipped = text.trim().slice(0, MAX_SPEECH_CHARS);
      if (!clipped) return;

      // Stop any previous playback or in-flight request
      clearErrorTimer();
      cleanupAudio();
      const myRequestId = ++requestIdRef.current;
      const cacheKey = `${language}\0${clipped}`;
      const cached = speechCache.get(cacheKey);

      if (cached) {
        const audio = new Audio();
        audioRef.current = audio;
        try {
          await playAudio(audio, cached.audioBase64, cached.mimeType, myRequestId);
        } catch {
          if (requestIdRef.current === myRequestId) {
            showError("unavailable");
          }
        }
        return;
      }

      // Unlock audio playback synchronously inside the tap handler for mobile browsers
      const audio = new Audio(SILENT_WAV_DATA_URI);
      audioRef.current = audio;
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
        if (requestIdRef.current !== myRequestId) return;

        speechCache.set(cacheKey, result);
        audio.pause();
        await playAudio(audio, result.audioBase64, result.mimeType, myRequestId);
      } catch (err: unknown) {
        if (requestIdRef.current !== myRequestId) return;
        const code: SpeechErrorCode =
          err instanceof SpeechError ? err.code : "unavailable";
        showError(code);
      }
    },
    [cleanupAudio, clearErrorTimer, playAudio, showError]
  );

  useEffect(() => {
    return () => {
      requestIdRef.current += 1;
      clearErrorTimer();
      cleanupAudio();
    };
  }, [cleanupAudio, clearErrorTimer]);

  return { state, speak, stop };
}
