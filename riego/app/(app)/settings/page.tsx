"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import { getMe, saveFarmerLanguage } from "@/lib/api";
import { getFarmer } from "@/lib/auth";
import { isSupportedLocale, setLocaleCookie } from "@/lib/locale";
import { performLogout } from "@/lib/logout";
import EmailAlertsCard from "@/components/EmailAlertsCard";
import InstallAppCard from "@/components/InstallAppCard";
import SmsAlertsCard from "@/components/SmsAlertsCard";
import {
  ArrowLeftIcon,
  CheckIcon,
  LogoutIcon,
  SettingsIcon,
  UserIcon,
} from "@/components/icons";

const LANGUAGE_CHOICES = [
  { code: "en", label: "English" },
  { code: "hi", label: "हिन्दी" },
  { code: "kn", label: "ಕನ್ನಡ" },
] as const;

function formatPhoneDisplay(phone?: string | null): string {
  if (!phone) return "";
  if (phone.length === 10) {
    return `+91 ${phone.slice(0, 5)} ${phone.slice(5)}`;
  }
  return `+91 ${phone}`;
}

export default function SettingsPage() {
  const router = useRouter();
  const locale = useLocale();
  const t = useTranslations("settings");
  const tCommon = useTranslations("common");

  const [profile, setProfile] = useState<{
    name: string;
    phone: string;
    village: string;
  } | null>(null);

  useEffect(() => {
    let cancelled = false;
    const cached = getFarmer();
    if (cached) {
      Promise.resolve().then(() => {
        if (!cancelled) {
          setProfile({
            name: cached.name,
            phone: cached.phone,
            village: cached.village,
          });
        }
      });
    }

    getMe()
      .then((me) => {
        if (!cancelled) {
          setProfile({
            name: me.name,
            phone: me.phone,
            village: me.village,
          });
        }
      })
      .catch(() => {
        // Keep cached profile if offline
      });

    return () => {
      cancelled = true;
    };
  }, []);

  const handleLanguageChange = (code: string) => {
    setLocaleCookie(code);
    router.refresh();
    if (isSupportedLocale(code)) {
      saveFarmerLanguage(code).catch(() => {});
    }
  };

  return (
    <div className="flex flex-col gap-6 min-w-0">
      {/* Header */}
      <div className="flex items-center justify-between gap-3 flex-wrap">
        <div className="flex items-center gap-3 min-w-0">
          <Link
            href="/"
            className="inline-flex items-center justify-center gap-2 min-h-[56px] px-4 py-3 rounded-2xl bg-white hover:bg-[#EFEAD8] active:scale-95 text-[#235334] font-bold text-sm border border-[#DCD6C0] transition-all shrink-0 shadow-xs"
          >
            <ArrowLeftIcon className="w-5 h-5 shrink-0" />
            <span>{t("back")}</span>
          </Link>
          <div className="flex items-center gap-2.5 min-w-0">
            <SettingsIcon className="w-6 h-6 text-[#235334] shrink-0 hidden sm:block" />
            <h1 className="text-2xl sm:text-3xl font-bold text-[#1B2D21] break-words">
              {t("title")}
            </h1>
          </div>
        </div>
      </div>

      {/* 1. Profile (read-only) */}
      <section className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-4 min-w-0">
        <div className="flex items-center gap-3 min-w-0">
          <div className="w-10 h-10 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-[#235334] shrink-0">
            <UserIcon className="w-5 h-5" />
          </div>
          <h2 className="text-xl font-semibold text-[#1B2D21] break-words">
            {t("profile.title")}
          </h2>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 min-w-0">
          <div className="p-3.5 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] min-w-0">
            <p className="text-xs font-semibold text-[#5F6E62]">
              {t("profile.nameLabel")}
            </p>
            <p className="text-base font-bold text-[#1B2D21] mt-0.5 break-words">
              {profile?.name || "—"}
            </p>
          </div>
          <div className="p-3.5 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] min-w-0">
            <p className="text-xs font-semibold text-[#5F6E62]">
              {t("profile.phoneLabel")}
            </p>
            <p className="text-base font-bold text-[#1B2D21] mt-0.5 break-words">
              {profile?.phone ? formatPhoneDisplay(profile.phone) : "—"}
            </p>
          </div>
          <div className="p-3.5 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] min-w-0">
            <p className="text-xs font-semibold text-[#5F6E62]">
              {t("profile.villageLabel")}
            </p>
            <p className="text-base font-bold text-[#1B2D21] mt-0.5 break-words">
              {profile?.village || "—"}
            </p>
          </div>
        </div>
      </section>

      {/* 2. Language */}
      <section className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-4 min-w-0">
        <div>
          <h2 className="text-xl font-semibold text-[#1B2D21] break-words">
            {t("language.title")}
          </h2>
          <p className="text-sm text-[#5F6E62] mt-0.5 break-words">
            {t("language.subtitle")}
          </p>
        </div>

        <div
          className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 min-w-0"
          role="radiogroup"
          aria-label={tCommon("languageSelectionAria")}
        >
          {LANGUAGE_CHOICES.map((lang) => {
            const isSelected = locale === lang.code;
            return (
              <button
                key={lang.code}
                type="button"
                role="radio"
                aria-checked={isSelected}
                onClick={() => handleLanguageChange(lang.code)}
                className={`w-full min-h-[56px] px-4 py-3 rounded-2xl border-2 font-bold text-base flex items-center justify-center gap-2 transition-all cursor-pointer ${
                  isSelected
                    ? "bg-[#EAF5EB] border-[#235334] text-[#235334]"
                    : "bg-[#FAF7EE] hover:bg-[#EFEAD8] border-[#DCD6C0] text-[#1B2D21]"
                }`}
              >
                {isSelected && <CheckIcon className="w-5 h-5 shrink-0" />}
                <span>{lang.label}</span>
              </button>
            );
          })}
        </div>
      </section>

      {/* 3. Email alerts */}
      <EmailAlertsCard />

      {/* 4. SMS alerts */}
      <SmsAlertsCard />

      {/* 5. Install app */}
      <InstallAppCard />

      {/* 6. Logout */}
      <section className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-3 min-w-0">
        <button
          type="button"
          onClick={() => performLogout(() => router.push("/welcome"))}
          className="w-full min-h-[56px] px-5 py-3 rounded-2xl bg-[#FAF7EE] hover:bg-[#FDF2F2] active:scale-95 border border-[#DCD6C0] text-[#DC2626] font-bold text-base flex items-center justify-center gap-2.5 transition-all cursor-pointer"
        >
          <LogoutIcon className="w-5 h-5 shrink-0" />
          <span>{tCommon("logOut")}</span>
        </button>
      </section>
    </div>
  );
}
