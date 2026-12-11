"use client";

import { useLocale, useTranslations } from "next-intl";
import { PushErrorCode } from "../lib/api";
import { SupportedLocale } from "../lib/locale";
import { usePushNotifications } from "../lib/usePushNotifications";
import { AlertIcon, BellIcon, CheckIcon, SendIcon } from "./icons";

function getErrorText(
  code: PushErrorCode | null,
  t: (key: string) => string
): string | null {
  if (!code) return null;
  if (code === "not_configured") return t("notConfigured");
  if (code === "limit") return t("testLimit");
  if (code === "network") return t("networkError");
  return t("otherError");
}

export default function PushNotificationsCard() {
  const locale = useLocale();
  const language: SupportedLocale =
    locale === "hi" || locale === "kn" ? locale : "en";
  const t = useTranslations("push");
  const tCommon = useTranslations("common");

  const {
    status,
    errorCode,
    testState,
    testErrorCode,
    enable,
    disable,
    sendTest,
  } = usePushNotifications(language);

  const isWorking = status === "working";
  const isOn = status === "on";
  const isBlockedState =
    status === "unsupported" ||
    status === "needsInstall" ||
    status === "unavailable" ||
    status === "denied";

  const statusMessage =
    status === "denied"
      ? t("denied")
      : status === "unsupported"
      ? t("unsupported")
      : status === "needsInstall"
      ? t("needsInstall")
      : status === "unavailable"
      ? t("unavailable")
      : getErrorText(errorCode, t);

  const testErrorText =
    testState === "error" ? getErrorText(testErrorCode, t) : null;

  return (
    <section className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-4 min-w-0">
      <div className="flex items-start justify-between gap-3 flex-wrap min-w-0">
        <div className="flex items-start gap-3 min-w-0 flex-1">
          <div className="w-10 h-10 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-[#235334] shrink-0">
            <BellIcon className="w-5 h-5" />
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

        {(status === "on" || status === "off" || status === "working") && (
          <span
            className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-bold border shrink-0 ${
              isOn
                ? "bg-[#EAF5EB] text-[#1E5128] border-[#A3D9A5]"
                : "bg-[#FAF7EE] text-[#5F6E62] border-[#DCD6C0]"
            }`}
          >
            {isOn ? (
              <CheckIcon className="w-3.5 h-3.5 shrink-0" />
            ) : (
              <BellIcon className="w-3.5 h-3.5 shrink-0" />
            )}
            <span>{isOn ? t("statusOn") : t("statusOff")}</span>
          </span>
        )}
      </div>

      {status === "checking" && (
        <p
          role="status"
          className="text-sm text-[#5F6E62] animate-pulse motion-reduce:animate-none"
        >
          {tCommon("loadingAria")}
        </p>
      )}

      {statusMessage && (
        <div
          role="status"
          className="flex items-start gap-2 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] px-4 py-3 text-sm font-medium text-[#1B2D21] min-w-0"
        >
          <AlertIcon className="w-4 h-4 shrink-0 text-[#92400E] mt-0.5" />
          <span className="break-words">{statusMessage}</span>
        </div>
      )}

      {!isBlockedState && status !== "checking" && (
        <div className="flex flex-col sm:flex-row gap-3 min-w-0">
          <button
            type="button"
            disabled={isWorking}
            onClick={isOn ? disable : enable}
            className={`min-h-[56px] px-5 py-3 rounded-2xl font-bold text-base flex items-center justify-center gap-2 transition-all motion-reduce:transition-none cursor-pointer disabled:opacity-50 disabled:cursor-not-allowed ${
              isOn
                ? "bg-[#FAF7EE] hover:bg-[#EFEAD8] active:scale-95 text-[#235334] border border-[#DCD6C0]"
                : "bg-[#235334] hover:bg-[#1A3E27] active:scale-95 text-[#FAF7EE] shadow-sm"
            }`}
          >
            <BellIcon className="w-5 h-5 shrink-0" />
            <span>
              {isWorking
                ? t("working")
                : isOn
                ? t("turnOff")
                : t("turnOn")}
            </span>
          </button>

          {isOn && (
            <button
              type="button"
              disabled={testState === "sending"}
              onClick={sendTest}
              className="min-h-[56px] px-5 py-3 rounded-2xl bg-[#FAF7EE] hover:bg-[#EFEAD8] active:scale-95 motion-reduce:transition-none text-[#235334] font-bold text-sm border border-[#DCD6C0] flex items-center justify-center gap-2 transition-all cursor-pointer disabled:opacity-50"
            >
              <SendIcon className="w-4 h-4 shrink-0" />
              <span>{t("sendTest")}</span>
            </button>
          )}
        </div>
      )}

      {testState === "sent" && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-2xl bg-[#EAF5EB] border border-[#A3D9A5] px-4 py-3 text-sm font-semibold text-[#1E5128] min-w-0"
        >
          <CheckIcon className="w-4 h-4 shrink-0" />
          <span className="break-words">{t("testSent")}</span>
        </div>
      )}

      {testErrorText && (
        <div
          role="status"
          className="flex items-center gap-2 rounded-2xl bg-[#FEE2E2] border border-[#FCA5A5] px-4 py-3 text-sm font-semibold text-[#991B1B] min-w-0"
        >
          <AlertIcon className="w-4 h-4 shrink-0" />
          <span className="break-words">{testErrorText}</span>
        </div>
      )}
    </section>
  );
}
