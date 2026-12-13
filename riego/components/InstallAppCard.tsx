"use client";

import { useEffect, useState } from "react";
import { useTranslations } from "next-intl";
import { CheckIcon, DownloadIcon } from "./icons";

interface BeforeInstallPromptEvent extends Event {
  prompt: () => Promise<void>;
  userChoice: Promise<{ outcome: "accepted" | "dismissed"; platform: string }>;
}

type InstallMode = "unknown" | "installed" | "prompt" | "ios" | "hidden";

export default function InstallAppCard() {
  const t = useTranslations("settings.install");

  const [mode, setMode] = useState<InstallMode>("unknown");
  const [deferredPrompt, setDeferredPrompt] =
    useState<BeforeInstallPromptEvent | null>(null);
  const [installing, setInstalling] = useState(false);

  useEffect(() => {
    if (typeof window === "undefined") return;

    const nav = window.navigator as Navigator & { standalone?: boolean };
    const isStandalone =
      window.matchMedia("(display-mode: standalone)").matches ||
      nav.standalone === true;

    const isIos =
      /iPad|iPhone|iPod/.test(nav.userAgent) &&
      !("MSStream" in window);

    Promise.resolve().then(() => {
      if (isStandalone) {
        setMode("installed");
      } else if (isIos) {
        setMode("ios");
      } else {
        setMode("hidden");
      }
    });

    const onBeforeInstallPrompt = (e: Event) => {
      e.preventDefault();
      setDeferredPrompt(e as BeforeInstallPromptEvent);
      setMode("prompt");
    };

    const onAppInstalled = () => {
      setDeferredPrompt(null);
      setMode("installed");
    };

    window.addEventListener("beforeinstallprompt", onBeforeInstallPrompt);
    window.addEventListener("appinstalled", onAppInstalled);

    return () => {
      window.removeEventListener("beforeinstallprompt", onBeforeInstallPrompt);
      window.removeEventListener("appinstalled", onAppInstalled);
    };
  }, []);

  if (mode === "unknown" || mode === "hidden") {
    return null;
  }

  const handleInstall = async () => {
    if (!deferredPrompt || installing) return;
    setInstalling(true);
    try {
      await deferredPrompt.prompt();
      const choice = await deferredPrompt.userChoice;
      if (choice.outcome === "accepted") {
        setDeferredPrompt(null);
        setMode("installed");
      }
    } catch {
      // Ignore browser prompt errors cleanly
    } finally {
      setInstalling(false);
    }
  };

  return (
    <section className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-4 min-w-0">
      <div className="flex items-start gap-3 min-w-0">
        <div className="w-10 h-10 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-[#235334] shrink-0">
          {mode === "installed" ? (
            <CheckIcon className="w-5 h-5" />
          ) : (
            <DownloadIcon className="w-5 h-5" />
          )}
        </div>
        <div className="min-w-0 flex-1">
          <h2 className="text-xl font-semibold text-[#1B2D21] break-words">
            {t("title")}
          </h2>
          <p className="text-sm text-[#5F6E62] mt-0.5 break-words">
            {t("subtitle")}
          </p>
        </div>
      </div>

      {mode === "installed" && (
        <div
          role="status"
          className="inline-flex items-center gap-2 px-4 py-3 rounded-2xl bg-[#EAF5EB] border border-[#A3D9A5] text-[#1E5128] text-sm font-bold self-start"
        >
          <CheckIcon className="w-4 h-4 shrink-0" />
          <span>{t("alreadyInstalled")}</span>
        </div>
      )}

      {mode === "prompt" && deferredPrompt && (
        <button
          type="button"
          disabled={installing}
          onClick={handleInstall}
          className="w-full min-h-[56px] px-5 py-3 rounded-2xl bg-[#235334] hover:bg-[#1A3E27] active:scale-95 text-[#FAF7EE] font-bold text-base flex items-center justify-center gap-2 transition-all shadow-sm cursor-pointer disabled:opacity-60"
        >
          <DownloadIcon className="w-5 h-5 shrink-0" />
          <span>{t("installButton")}</span>
        </button>
      )}

      {mode === "ios" && (
        <p className="text-sm text-[#1B2D21] font-medium bg-[#FAF7EE] border border-[#DCD6C0] rounded-2xl p-4 break-words">
          {t("iosSteps")}
        </p>
      )}
    </section>
  );
}
