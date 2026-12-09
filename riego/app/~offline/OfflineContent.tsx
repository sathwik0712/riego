"use client";

import { useEffect, useState } from "react";
import { SensorOfflineIcon } from "@/components/icons";
import {
  LOCALE_COOKIE_NAME,
  SupportedLocale,
  isSupportedLocale,
} from "@/lib/locale";
import en from "@/messages/en.json";
import hi from "@/messages/hi.json";
import kn from "@/messages/kn.json";

const OFFLINE_MESSAGES: Record<
  SupportedLocale,
  { title?: string; description?: string; tryAgain?: string }
> = {
  en: en.offline,
  hi: hi.offline,
  kn: kn.offline,
};

function readLocaleCookie(): SupportedLocale {
  if (typeof document === "undefined") return "en";
  for (const part of document.cookie.split(";")) {
    const trimmed = part.trim();
    if (trimmed.startsWith(`${LOCALE_COOKIE_NAME}=`)) {
      const value = trimmed.slice(LOCALE_COOKIE_NAME.length + 1);
      if (isSupportedLocale(value)) return value;
    }
  }
  return "en";
}

export default function OfflineContent() {
  const [locale, setLocale] = useState<SupportedLocale>("en");

  useEffect(() => {
    const cookieLocale = readLocaleCookie();
    document.documentElement.lang = cookieLocale;
    if (cookieLocale !== "en") {
      queueMicrotask(() => setLocale(cookieLocale));
    }
  }, []);

  const current = OFFLINE_MESSAGES[locale];
  const title = current.title || en.offline.title;
  const description = current.description || en.offline.description;
  const tryAgain = current.tryAgain || en.offline.tryAgain;

  return (
    <main className="min-h-screen bg-[#FAF7EE] text-[#1B2D21] flex items-center justify-center p-4 overflow-x-hidden">
      <div className="w-full max-w-md bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col items-center text-center gap-4">
        <div className="w-12 h-12 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-[#235334] shrink-0">
          <SensorOfflineIcon className="w-6 h-6" />
        </div>

        <h1 className="text-2xl font-bold text-[#1B2D21] leading-tight">
          {title}
        </h1>

        <p className="text-base text-[#5F6E62] leading-relaxed">
          {description}
        </p>

        <button
          type="button"
          onClick={() => window.location.reload()}
          className="w-full min-h-[56px] px-6 py-3 rounded-2xl bg-[#235334] hover:bg-[#1A3E27] active:scale-95 text-[#FAF7EE] font-bold text-base transition-all cursor-pointer"
        >
          {tryAgain}
        </button>
      </div>
    </main>
  );
}
