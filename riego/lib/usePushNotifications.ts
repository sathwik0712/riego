"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import {
  getPushPublicKey,
  PushError,
  PushErrorCode,
  sendTestPush,
  subscribePush,
  unsubscribePush,
} from "./api";
import { SupportedLocale } from "./locale";

export type PushStatus =
  | "checking"
  | "unsupported"
  | "needsInstall"
  | "unavailable"
  | "denied"
  | "off"
  | "on"
  | "working";

function urlBase64ToUint8Array(base64String: string): Uint8Array<ArrayBuffer> {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = atob(base64);
  const buffer = new ArrayBuffer(rawData.length);
  const outputArray = new Uint8Array(buffer);
  for (let i = 0; i < rawData.length; i += 1) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}

function isIosNotStandalone(): boolean {
  if (typeof window === "undefined" || typeof navigator === "undefined") {
    return false;
  }
  const ua = navigator.userAgent || "";
  const isIos =
    /iPad|iPhone|iPod/.test(ua) ||
    (navigator.platform === "MacIntel" && navigator.maxTouchPoints > 1);
  if (!isIos) return false;

  const isStandalone =
    window.matchMedia("(display-mode: standalone)").matches ||
    Boolean((navigator as Navigator & { standalone?: boolean }).standalone);
  return !isStandalone;
}

/** Best-effort unsubscribe on logout so shared phones stop receiving the previous farmer's alerts. */
export function unsubscribeDeviceOnLogout(): void {
  if (typeof window === "undefined" || !("serviceWorker" in navigator)) return;
  try {
    void navigator.serviceWorker
      .getRegistration()
      .then((reg) => reg?.pushManager?.getSubscription())
      .then((sub) => {
        if (!sub) return;
        const endpoint = sub.endpoint;
        if (endpoint) {
          void unsubscribePush(endpoint).catch(() => {});
        }
        return sub.unsubscribe().catch(() => false);
      })
      .catch(() => {});
  } catch {
    // Never block logout
  }
}

export function usePushNotifications(language: SupportedLocale) {
  const [status, setStatus] = useState<PushStatus>("checking");
  const [errorCode, setErrorCode] = useState<PushErrorCode | null>(null);
  const [testState, setTestState] = useState<"idle" | "sending" | "sent" | "error">("idle");
  const [testErrorCode, setTestErrorCode] = useState<PushErrorCode | null>(null);
  const testTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    let cancelled = false;

    async function checkInitial() {
      if (
        typeof window === "undefined" ||
        !("Notification" in window) ||
        !("serviceWorker" in navigator) ||
        !("PushManager" in window)
      ) {
        if (!cancelled) setStatus("unsupported");
        return;
      }

      if (isIosNotStandalone()) {
        if (!cancelled) setStatus("needsInstall");
        return;
      }

      try {
        // Never await navigator.serviceWorker.ready because it hangs if no SW is registered
        const registration = await navigator.serviceWorker.getRegistration();
        if (!registration || !registration.active) {
          if (!cancelled) setStatus("unavailable");
          return;
        }

        if (Notification.permission === "denied") {
          if (!cancelled) setStatus("denied");
          return;
        }

        const existingSub = await registration.pushManager.getSubscription();
        if (!cancelled) {
          setStatus(existingSub ? "on" : "off");
        }
      } catch {
        if (!cancelled) setStatus("unavailable");
      }
    }

    void checkInitial();
    return () => {
      cancelled = true;
    };
  }, []);

  // Quietly update subscription language when app language changes while notifications are on
  useEffect(() => {
    if (status !== "on") return;
    if (typeof window === "undefined" || !("serviceWorker" in navigator)) return;

    let cancelled = false;
    void navigator.serviceWorker
      .getRegistration()
      .then((reg) => reg?.pushManager?.getSubscription())
      .then((sub) => {
        if (cancelled || !sub) return;
        return subscribePush(sub.toJSON(), language);
      })
      .catch(() => {
        // Ignore silent language sync errors
      });

    return () => {
      cancelled = true;
    };
  }, [status, language]);

  useEffect(() => {
    return () => {
      if (testTimerRef.current !== null) {
        clearTimeout(testTimerRef.current);
      }
    };
  }, []);

  const enable = useCallback(async () => {
    if (typeof window === "undefined" || !("Notification" in window)) {
      setStatus("unsupported");
      return;
    }

    setErrorCode(null);
    setTestState("idle");

    let permission: NotificationPermission;
    try {
      permission = await Notification.requestPermission();
    } catch {
      setErrorCode("other");
      setStatus("off");
      return;
    }

    if (permission === "denied") {
      setStatus("denied");
      return;
    }
    if (permission !== "granted") {
      setStatus("off");
      return;
    }

    setStatus("working");
    try {
      const registration = await navigator.serviceWorker.getRegistration();
      if (!registration || !registration.active) {
        setStatus("unavailable");
        return;
      }

      const publicKey = await getPushPublicKey();
      const applicationServerKey = urlBase64ToUint8Array(publicKey);
      const subscription = await registration.pushManager.subscribe({
        userVisibleOnly: true,
        applicationServerKey,
      });

      try {
        await subscribePush(subscription.toJSON(), language);
      } catch (err: unknown) {
        await subscription.unsubscribe().catch(() => {});
        throw err;
      }

      setStatus("on");
    } catch (err: unknown) {
      setErrorCode(err instanceof PushError ? err.code : "other");
      setStatus("off");
    }
  }, [language]);

  const disable = useCallback(async () => {
    setErrorCode(null);
    setTestState("idle");
    setStatus("working");

    try {
      const registration = await navigator.serviceWorker.getRegistration();
      const subscription = await registration?.pushManager?.getSubscription();
      if (subscription) {
        const endpoint = subscription.endpoint;
        await subscription.unsubscribe().catch(() => {});
        if (endpoint) {
          await unsubscribePush(endpoint).catch(() => {});
        }
      }
    } catch {
      // Still report off
    } finally {
      setStatus("off");
    }
  }, []);

  const sendTest = useCallback(async () => {
    if (testTimerRef.current !== null) {
      clearTimeout(testTimerRef.current);
      testTimerRef.current = null;
    }
    setTestState("sending");
    setTestErrorCode(null);

    try {
      await sendTestPush();
      setTestState("sent");
      testTimerRef.current = setTimeout(() => {
        testTimerRef.current = null;
        setTestState("idle");
      }, 5000);
    } catch (err: unknown) {
      setTestErrorCode(err instanceof PushError ? err.code : "other");
      setTestState("error");
    }
  }, []);

  return {
    status,
    errorCode,
    testState,
    testErrorCode,
    enable,
    disable,
    sendTest,
  };
}
