"use client";

import { useCallback, useEffect, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { ApiError, getSmsSettings, saveSmsSettings } from "../lib/api";
import { SmsSettingsResponse } from "../lib/types";
import ErrorNotice from "./ErrorNotice";
import { AlertIcon, CheckIcon, CloseIcon, MessageCircleIcon } from "./icons";

export default function SmsAlertsCard() {
  const t = useTranslations("smsAlerts");
  const tRoot = useTranslations();

  const [loading, setLoading] = useState(true);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [settings, setSettings] = useState<SmsSettingsResponse | null>(null);
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [statusMsg, setStatusMsg] = useState<string | null>(null);

  const timerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (timerRef.current) clearTimeout(timerRef.current);
    };
  }, []);

  const fetchSettings = useCallback(async () => {
    setLoading(true);
    setLoadError(null);
    try {
      const res = await getSmsSettings();
      setSettings(res);
    } catch (err: unknown) {
      setLoadError(
        err instanceof ApiError ? err.message : tRoot("apiErrors.generic")
      );
    } finally {
      setLoading(false);
    }
  }, [tRoot]);

  useEffect(() => {
    let cancelled = false;
    Promise.resolve().then(() => {
      if (!cancelled) {
        fetchSettings();
      }
    });
    return () => {
      cancelled = true;
    };
  }, [fetchSettings]);

  const handleToggle = async (nextEnabled: boolean) => {
    if (saving || !settings) return;
    if (settings.enabled === nextEnabled) return;

    if (timerRef.current) {
      clearTimeout(timerRef.current);
      timerRef.current = null;
    }

    setSaving(true);
    setSaveError(null);
    setStatusMsg(null);

    try {
      const updated = await saveSmsSettings(nextEnabled);
      setSettings(updated);
      setStatusMsg(updated.enabled ? t("turnedOn") : t("turnedOff"));
      timerRef.current = setTimeout(() => {
        setStatusMsg(null);
      }, 5000);
    } catch (err: unknown) {
      setSaveError(
        err instanceof ApiError ? err.message : tRoot("apiErrors.generic")
      );
    } finally {
      setSaving(false);
    }
  };

  const isOn = Boolean(settings?.enabled);

  return (
    <section className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-4 min-w-0">
      {/* Header */}
      <div className="flex items-start justify-between gap-3 flex-wrap min-w-0">
        <div className="flex items-start gap-3 min-w-0 flex-1">
          <div className="w-10 h-10 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-[#235334] shrink-0">
            <MessageCircleIcon className="w-5 h-5" />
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

        {!loading && !loadError && settings && (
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
              <CloseIcon className="w-3.5 h-3.5 shrink-0" />
            )}
            <span>{isOn ? t("statusOn") : t("statusOff")}</span>
          </span>
        )}
      </div>

      {/* Loading */}
      {loading && (
        <div
          role="status"
          className="p-4 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] text-sm font-medium text-[#5F6E62] flex items-center gap-2 min-w-0"
        >
          <span
            className="w-4 h-4 rounded-full border-2 border-[#235334]/30 border-t-[#235334] motion-safe:animate-spin shrink-0"
            aria-hidden="true"
          />
          <span className="break-words">{t("loading")}</span>
        </div>
      )}

      {/* Load error */}
      {!loading && loadError && (
        <ErrorNotice message={loadError} onRetry={fetchSettings} />
      )}

      {/* Loaded content */}
      {!loading && !loadError && settings && (
        <>
          {settings.phone_last4 && (
            <p className="text-sm text-[#1B2D21] font-medium bg-[#FAF7EE] border border-[#DCD6C0] rounded-2xl p-3.5 break-words">
              {t("phoneHint", { last4: settings.phone_last4 })}
            </p>
          )}

          <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 min-w-0">
            <button
              type="button"
              disabled={saving}
              aria-pressed={isOn}
              onClick={() => handleToggle(true)}
              className={`w-full min-h-[56px] px-4 py-3 rounded-2xl border font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition-all cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed ${
                isOn
                  ? "bg-[#235334] border-[#235334] text-[#FAF7EE] shadow-sm"
                  : "bg-[#FAF7EE] hover:bg-[#F2EDDC] border-[#DCD6C0] text-[#1B2D21]"
              }`}
            >
              <CheckIcon className="w-5 h-5 shrink-0" />
              <span className="break-words">
                {saving && !isOn ? t("saving") : t("turnOn")}
              </span>
            </button>

            <button
              type="button"
              disabled={saving}
              aria-pressed={!isOn}
              onClick={() => handleToggle(false)}
              className={`w-full min-h-[56px] px-4 py-3 rounded-2xl border font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition-all cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed ${
                !isOn
                  ? "bg-[#EFEAD8] border-[#235334] text-[#1B2D21]"
                  : "bg-[#FAF7EE] hover:bg-[#F2EDDC] border-[#DCD6C0] text-[#5F6E62]"
              }`}
            >
              <CloseIcon className="w-5 h-5 shrink-0" />
              <span className="break-words">
                {saving && isOn ? t("saving") : t("turnOff")}
              </span>
            </button>
          </div>

          <p className="text-xs text-[#5F6E62] break-words">
            {t("importantOnlyNote")}
          </p>

          {statusMsg && (
            <div
              role="status"
              className="p-3.5 rounded-2xl bg-[#EAF5EB] border border-[#A3D9A5] text-[#1E5128] text-sm font-medium flex items-center gap-2 min-w-0"
            >
              <CheckIcon className="w-4 h-4 shrink-0" />
              <span className="break-words">{statusMsg}</span>
            </div>
          )}

          {saveError && (
            <div
              role="status"
              className="p-3.5 rounded-2xl bg-[#FDF2F2] border border-[#FCA5A5] text-[#991B1B] text-sm font-medium flex items-center gap-2 min-w-0"
            >
              <AlertIcon className="w-4 h-4 shrink-0" />
              <span className="break-words">{saveError}</span>
            </div>
          )}
        </>
      )}
    </section>
  );
}
