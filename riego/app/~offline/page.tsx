"use client";

import { useTranslations } from "next-intl";
import { SensorOfflineIcon } from "@/components/icons";

export default function OfflinePage() {
  const t = useTranslations("offline");

  return (
    <main className="min-h-screen bg-[#FAF7EE] text-[#1B2D21] flex items-center justify-center p-4 overflow-x-hidden">
      <div className="w-full max-w-md bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col items-center text-center gap-4">
        <div className="w-12 h-12 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-[#235334] shrink-0">
          <SensorOfflineIcon className="w-6 h-6" />
        </div>

        <h1 className="text-2xl font-bold text-[#1B2D21] leading-tight">
          {t("title")}
        </h1>

        <p className="text-base text-[#5F6E62] leading-relaxed">
          {t("description")}
        </p>

        <button
          type="button"
          onClick={() => window.location.reload()}
          className="w-full min-h-[56px] px-6 py-3 rounded-2xl bg-[#235334] hover:bg-[#1A3E27] active:scale-95 text-[#FAF7EE] font-bold text-base transition-all cursor-pointer"
        >
          {t("tryAgain")}
        </button>
      </div>
    </main>
  );
}
