"use client";

import { useEffect, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import { ApiError, saveAlertSettings } from "../lib/api";
import { formatNumber } from "../lib/format";
import { AlertSettingsResponse } from "../lib/types";
import ErrorNotice from "./ErrorNotice";
import {
  AlertIcon,
  BellIcon,
  CheckIcon,
  EditIcon,
  MinusIcon,
  PlusIcon,
} from "./icons";

interface AlertLimitsCardProps {
  fieldId: number;
  settings: AlertSettingsResponse | null;
  isLoading?: boolean;
  loadError: string | null;
  onRetryLoad: () => void;
  onUpdated: (next: AlertSettingsResponse) => void;
  locale: string;
}

interface LimitRowProps {
  label: string;
  customValue: number | null;
  defaultValue: number;
  min: number;
  max: number;
  step: number;
  formatValue: (val: number) => string;
  decreaseAria: string;
  increaseAria: string;
  onChange: (next: number | null) => void;
  disabled: boolean;
}

function LimitRow({
  label,
  customValue,
  defaultValue,
  min,
  max,
  step,
  formatValue,
  decreaseAria,
  increaseAria,
  onChange,
  disabled,
}: LimitRowProps) {
  const t = useTranslations("alertLimits");
  const isCustom = customValue !== null;
  const displayedValue = customValue ?? defaultValue;

  const handleStep = (delta: number) => {
    const base = customValue ?? defaultValue;
    const next = Math.min(max, Math.max(min, base + delta));
    onChange(next);
  };

  return (
    <div className="rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] p-4 flex flex-col gap-3 min-w-0">
      <div className="flex items-start justify-between gap-2 flex-wrap min-w-0">
        <p className="text-sm font-semibold text-[#1B2D21] leading-snug break-words flex-1 min-w-0">
          {label}
        </p>
        <span
          className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-xs font-semibold border shrink-0 ${
            isCustom
              ? "bg-[#EAF5EB] text-[#1E5128] border-[#A3D9A5]"
              : "bg-white text-[#235334] border-[#DCD6C0]"
          }`}
        >
          {isCustom ? (
            <EditIcon className="w-3.5 h-3.5 shrink-0" />
          ) : (
            <CheckIcon className="w-3.5 h-3.5 shrink-0" />
          )}
          <span>{isCustom ? t("yourLimit") : t("usingStandard")}</span>
        </span>
      </div>

      {/* Minus, value, plus in one row at >= 320px */}
      <div className="flex items-center justify-between gap-2 min-w-0">
        <button
          type="button"
          onClick={() => handleStep(-step)}
          disabled={disabled || displayedValue <= min}
          aria-label={decreaseAria}
          className="min-w-[56px] min-h-[56px] w-14 h-14 shrink-0 rounded-2xl bg-white hover:bg-[#EFEAD8] active:scale-95 motion-reduce:transition-none border border-[#DCD6C0] text-[#235334] flex items-center justify-center transition-all disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
        >
          <MinusIcon className="w-5 h-5" />
        </button>

        <p className="flex-1 min-w-0 text-center text-xl sm:text-2xl font-bold text-[#1B2D21] break-words">
          {formatValue(displayedValue)}
        </p>

        <button
          type="button"
          onClick={() => handleStep(step)}
          disabled={disabled || displayedValue >= max}
          aria-label={increaseAria}
          className="min-w-[56px] min-h-[56px] w-14 h-14 shrink-0 rounded-2xl bg-white hover:bg-[#EFEAD8] active:scale-95 motion-reduce:transition-none border border-[#DCD6C0] text-[#235334] flex items-center justify-center transition-all disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
        >
          <PlusIcon className="w-5 h-5" />
        </button>
      </div>

      <div className="flex items-center justify-between gap-2 flex-wrap min-w-0">
        <p className="text-xs text-[#5F6E62] break-words">
          {t("standardValue", { value: formatValue(defaultValue) })}
        </p>
        {isCustom && (
          <button
            type="button"
            onClick={() => onChange(null)}
            disabled={disabled}
            className="inline-flex items-center gap-1.5 min-h-[56px] px-4 py-2 rounded-2xl bg-white hover:bg-[#EFEAD8] active:scale-95 motion-reduce:transition-none border border-[#DCD6C0] text-[#235334] font-semibold text-sm transition-all cursor-pointer disabled:opacity-50"
          >
            <CheckIcon className="w-4 h-4 shrink-0" />
            <span>{t("useStandard")}</span>
          </button>
        )}
      </div>
    </div>
  );
}

export default function AlertLimitsCard({
  fieldId,
  settings,
  isLoading = false,
  loadError,
  onRetryLoad,
  onUpdated,
  locale,
}: AlertLimitsCardProps) {
  const t = useTranslations("alertLimits");
  const tCommon = useTranslations("common");

  const [draftDry, setDraftDry] = useState<number | null>(
    settings?.dry_limit ?? null
  );
  const [draftOffline, setDraftOffline] = useState<number | null>(
    settings?.offline_hours ?? null
  );
  const [draftRain, setDraftRain] = useState<number | null>(
    settings?.rain_mm ?? null
  );
  const [saving, setSaving] = useState(false);
  const [saveError, setSaveError] = useState<string | null>(null);
  const [showSuccess, setShowSuccess] = useState(false);
  const successTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    let cancelled = false;
    Promise.resolve().then(() => {
      if (!cancelled && settings) {
        setDraftDry(settings.dry_limit);
        setDraftOffline(settings.offline_hours);
        setDraftRain(settings.rain_mm);
      }
    });
    return () => {
      cancelled = true;
    };
  }, [settings]);

  useEffect(() => {
    return () => {
      if (successTimerRef.current !== null) {
        clearTimeout(successTimerRef.current);
      }
    };
  }, []);

  const showSavedBanner = () => {
    if (successTimerRef.current !== null) {
      clearTimeout(successTimerRef.current);
    }
    setShowSuccess(true);
    successTimerRef.current = setTimeout(() => {
      successTimerRef.current = null;
      setShowSuccess(false);
    }, 5000);
  };

  const runSave = async (payload: {
    dry_limit: number | null;
    offline_hours: number | null;
    rain_mm: number | null;
  }) => {
    setSaving(true);
    setSaveError(null);
    setShowSuccess(false);
    try {
      const updated = await saveAlertSettings(fieldId, payload);
      setDraftDry(updated.dry_limit);
      setDraftOffline(updated.offline_hours);
      setDraftRain(updated.rain_mm);
      onUpdated(updated);
      showSavedBanner();
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 422) {
        setSaveError(t("invalidRange"));
      } else {
        setSaveError(t("saveError"));
      }
    } finally {
      setSaving(false);
    }
  };

  const hasChanges =
    settings !== null &&
    (draftDry !== settings.dry_limit ||
      draftOffline !== settings.offline_hours ||
      draftRain !== settings.rain_mm);

  const anyCustom =
    settings !== null &&
    (settings.dry_limit !== null ||
      settings.offline_hours !== null ||
      settings.rain_mm !== null ||
      draftDry !== null ||
      draftOffline !== null ||
      draftRain !== null);

  return (
    <section className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-4 min-w-0">
      <div className="flex items-start gap-3 min-w-0">
        <div className="w-10 h-10 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-[#235334] shrink-0">
          <BellIcon className="w-5 h-5" />
        </div>
        <div className="min-w-0 flex-1">
          <h2 className="text-xl font-semibold text-[#1B2D21] break-words">
            {t("title")}
          </h2>
          <p className="text-sm text-[#5F6E62] mt-1 break-words">
            {t("subtitle")}
          </p>
        </div>
      </div>

      {loadError ? (
        <ErrorNotice message={loadError} onRetry={onRetryLoad} />
      ) : isLoading || !settings ? (
        // Show a loading state (never an empty card) when settings have not arrived yet
        <p
          role="status"
          className="text-sm text-[#5F6E62] animate-pulse motion-reduce:animate-none"
        >
          {tCommon("loadingAria")}
        </p>
      ) : (
        <>
          <div className="flex flex-col gap-3 min-w-0">
            <LimitRow
              label={t("dryLabel")}
              customValue={draftDry}
              defaultValue={settings.defaults.dry_limit}
              min={10}
              max={85}
              step={1}
              formatValue={(val) =>
                t("percentValue", { value: formatNumber(val, locale) })
              }
              decreaseAria={t("decreaseDryAria")}
              increaseAria={t("increaseDryAria")}
              onChange={setDraftDry}
              disabled={saving}
            />

            <LimitRow
              label={t("offlineLabel")}
              customValue={draftOffline}
              defaultValue={settings.defaults.offline_hours}
              min={2}
              max={72}
              step={1}
              formatValue={(val) => t("hoursValue", { value: val })}
              decreaseAria={t("decreaseOfflineAria")}
              increaseAria={t("increaseOfflineAria")}
              onChange={setDraftOffline}
              disabled={saving}
            />

            <LimitRow
              label={t("rainLabel")}
              customValue={draftRain}
              defaultValue={Math.round(settings.defaults.rain_mm)}
              min={5}
              max={100}
              step={5}
              formatValue={(val) =>
                t("mmValue", { value: formatNumber(val, locale) })
              }
              decreaseAria={t("decreaseRainAria")}
              increaseAria={t("increaseRainAria")}
              onChange={setDraftRain}
              disabled={saving}
            />
          </div>

          {showSuccess && (
            <div
              role="status"
              className="flex items-center gap-2 rounded-2xl bg-[#EAF5EB] border border-[#A3D9A5] px-4 py-3 text-sm font-semibold text-[#1E5128] min-w-0"
            >
              <CheckIcon className="w-4 h-4 shrink-0" />
              <span className="break-words">{t("savedSuccess")}</span>
            </div>
          )}

          {saveError && (
            <div
              role="alert"
              className="flex items-center justify-between gap-3 flex-wrap rounded-2xl bg-[#FEE2E2] border border-[#FCA5A5] px-4 py-3 text-sm font-semibold text-[#991B1B] min-w-0"
            >
              <div className="flex items-center gap-2 min-w-0 flex-1">
                <AlertIcon className="w-4 h-4 shrink-0" />
                <span className="break-words">{saveError}</span>
              </div>
              <button
                type="button"
                onClick={() =>
                  runSave({
                    dry_limit: draftDry,
                    offline_hours: draftOffline,
                    rain_mm: draftRain,
                  })
                }
                disabled={saving}
                className="min-h-[44px] px-4 py-2 rounded-xl bg-white border border-[#FCA5A5] text-[#991B1B] font-bold text-xs cursor-pointer"
              >
                {t("save")}
              </button>
            </div>
          )}

          <div className="flex flex-col sm:flex-row gap-3 pt-1">
            <button
              type="button"
              disabled={!hasChanges || saving}
              onClick={() =>
                runSave({
                  dry_limit: draftDry,
                  offline_hours: draftOffline,
                  rain_mm: draftRain,
                })
              }
              className="flex-1 min-h-[56px] px-6 py-3 rounded-2xl bg-[#235334] hover:bg-[#1A3E27] active:scale-95 motion-reduce:transition-none text-[#FAF7EE] font-bold text-base transition-all shadow-sm disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer"
            >
              {saving ? t("saving") : t("save")}
            </button>

            {anyCustom && (
              <button
                type="button"
                disabled={saving}
                onClick={() =>
                  runSave({
                    dry_limit: null,
                    offline_hours: null,
                    rain_mm: null,
                  })
                }
                className="min-h-[56px] px-5 py-3 rounded-2xl bg-[#FAF7EE] hover:bg-[#EFEAD8] active:scale-95 motion-reduce:transition-none text-[#235334] font-bold text-sm border border-[#DCD6C0] transition-all disabled:opacity-50 cursor-pointer"
              >
                {t("resetAll")}
              </button>
            )}
          </div>
        </>
      )}
    </section>
  );
}
