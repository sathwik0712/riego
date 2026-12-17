"use client";

import { useCallback, useEffect, useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";
import { useLocale, useTranslations } from "next-intl";
import {
  ApiError,
  getAlertSettings,
  getField,
  getFieldConditions,
  getIrrigationLog,
  getSensorHistory,
} from "@/lib/api";
import {
  getCachedFieldLogs,
  getCachedSensorHistory,
  loadDashboardCache,
  setCachedFieldLogs,
  setCachedSensorHistory,
} from "@/lib/cache";
import { getFieldMoistureDisplay } from "@/lib/fieldStatus";
import { formatDate, formatNumber, formatTime } from "@/lib/format";
import {
  estimateLogLiters,
  summarizeIrrigationWeeks,
  summarizeMoistureTimeline,
} from "@/lib/irrigationSummary";
import { translateOptionValue } from "@/lib/optionLabels";
import {
  AlertSettingsResponse,
  BackendField,
  FieldConditions,
  IrrigationLogEntry,
  SensorReading,
} from "@/lib/types";
import AlertLimitsCard from "@/components/AlertLimitsCard";
import DownloadReportCard from "@/components/DownloadReportCard";
import ErrorNotice from "@/components/ErrorNotice";
import FieldActions from "@/components/FieldActions";
import FieldInfoCard from "@/components/FieldInfoCard";
import {
  SoilMoistureChartCard,
  WateringBarChartCard,
} from "@/components/FieldDetailCharts";
import LoadingCard from "@/components/LoadingCard";
import {
  AlertIcon,
  ArrowLeftIcon,
  CheckIcon,
  ClockIcon,
  DropIcon,
  SproutIcon,
} from "@/components/icons";

export default function FieldDetailPage() {
  const params = useParams();
  const rawId = Array.isArray(params?.id) ? params.id[0] : params?.id;
  const fieldId = Number(rawId);
  const isValidId = Number.isInteger(fieldId) && fieldId > 0;

  const locale = useLocale();
  const tRoot = useTranslations();
  const t = useTranslations("fieldDetail");
  const tFieldStatus = useTranslations("fieldStatus");
  const tFieldCard = useTranslations("fieldCard");

  const [field, setField] = useState<BackendField | null>(null);
  const [conditions, setConditions] = useState<FieldConditions | null>(null);
  const [conditionsError, setConditionsError] = useState(false);
  const [logs, setLogs] = useState<IrrigationLogEntry[]>([]);
  const [sensorReadings, setSensorReadings] = useState<SensorReading[]>([]);
  const [historyError, setHistoryError] = useState<string | null>(null);
  const [alertSettings, setAlertSettings] = useState<AlertSettingsResponse | null>(null);
  const [alertSettingsLoading, setAlertSettingsLoading] = useState(false);
  const [alertSettingsError, setAlertSettingsError] = useState<string | null>(null);
  const [loading, setLoading] = useState(true);
  const [notFound, setNotFound] = useState(false);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadData = useCallback(async () => {
    if (!isValidId) {
      setNotFound(true);
      setLoading(false);
      return;
    }

    setLoading(true);
    setNotFound(false);
    setErrorMsg(null);
    setConditionsError(false);
    setHistoryError(null);
    setAlertSettingsError(null);

    try {
      const [fieldRes, condRes, logsRes, histRes, settingsRes] = await Promise.allSettled([
        getField(fieldId),
        getFieldConditions(fieldId),
        getIrrigationLog(fieldId, 14),
        getSensorHistory(fieldId, 168),
        getAlertSettings(fieldId),
      ]);

      if (fieldRes.status === "rejected") {
        throw fieldRes.reason;
      }
      setField(fieldRes.value);

      if (condRes.status === "fulfilled") {
        setConditions(condRes.value);
      } else {
        const cachedCond = loadDashboardCache()?.conditionsByFieldId?.[fieldId] ?? null;
        if (cachedCond) {
          setConditions(cachedCond);
        } else {
          setConditionsError(true);
        }
      }

      if (logsRes.status === "fulfilled") {
        setLogs(logsRes.value.logs);
        setCachedFieldLogs(fieldId, logsRes.value.logs);
      } else {
        const cachedLogs = getCachedFieldLogs(fieldId);
        if (cachedLogs) {
          setLogs(cachedLogs);
        }
      }

      if (histRes.status === "fulfilled") {
        setSensorReadings(histRes.value.readings);
        setCachedSensorHistory(fieldId, histRes.value.readings);
      } else {
        const cachedHist = getCachedSensorHistory(fieldId);
        if (cachedHist) {
          setSensorReadings(cachedHist);
        } else {
          setHistoryError(
            histRes.reason instanceof ApiError
              ? histRes.reason.message
              : tRoot("apiErrors.generic")
          );
        }
      }

      if (settingsRes.status === "fulfilled") {
        setAlertSettings(settingsRes.value);
      } else {
        setAlertSettingsError(
          settingsRes.reason instanceof ApiError
            ? settingsRes.reason.message
            : tRoot("apiErrors.generic")
        );
      }
    } catch (err: unknown) {
      if (err instanceof ApiError && err.status === 404) {
        setNotFound(true);
      } else {
        const dashCache = loadDashboardCache();
        const cachedField = dashCache?.fields?.find((f) => f.id === fieldId) ?? null;
        if (cachedField) {
          setField(cachedField);
          const cachedCond = dashCache?.conditionsByFieldId?.[fieldId] ?? null;
          if (cachedCond) {
            setConditions(cachedCond);
          } else {
            setConditionsError(true);
          }
          setLogs(getCachedFieldLogs(fieldId) ?? []);
          setSensorReadings(getCachedSensorHistory(fieldId) ?? []);
          setAlertSettingsError(
            err instanceof ApiError ? err.message : tRoot("apiErrors.network")
          );
        } else {
          setErrorMsg(
            err instanceof ApiError ? err.message : tRoot("apiErrors.generic")
          );
        }
      }
    } finally {
      setLoading(false);
    }
  }, [fieldId, isValidId, tRoot]);

  const retryHistory = useCallback(async () => {
    if (!isValidId) return;
    setHistoryError(null);
    try {
      const res = await getSensorHistory(fieldId, 168);
      setSensorReadings(res.readings);
      setCachedSensorHistory(fieldId, res.readings);
    } catch (err: unknown) {
      setHistoryError(
        err instanceof ApiError ? err.message : tRoot("apiErrors.generic")
      );
    }
  }, [fieldId, isValidId, tRoot]);

  const retryAlertSettings = useCallback(async () => {
    if (!isValidId) return;
    setAlertSettingsError(null);
    setAlertSettingsLoading(true);
    try {
      const res = await getAlertSettings(fieldId);
      setAlertSettings(res);
    } catch (err: unknown) {
      setAlertSettingsError(
        err instanceof ApiError ? err.message : tRoot("apiErrors.generic")
      );
    } finally {
      setAlertSettingsLoading(false);
    }
  }, [fieldId, isValidId, tRoot]);

  useEffect(() => {
    let cancelled = false;
    Promise.resolve().then(() => {
      if (!cancelled) {
        loadData();
      }
    });
    return () => {
      cancelled = true;
    };
  }, [loadData]);

  if (loading) {
    return (
      <div className="flex flex-col gap-6 min-w-0">
        <LoadingCard />
      </div>
    );
  }

  if (notFound) {
    return (
      <div className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col items-start gap-4 min-w-0">
        <div className="flex items-center gap-3 text-[#991B1B]">
          <AlertIcon className="w-6 h-6 shrink-0" />
          <h1 className="text-xl font-bold text-[#1B2D21] break-words">
            {t("notFoundTitle")}
          </h1>
        </div>
        <p className="text-sm text-[#5F6E62] break-words">{t("notFoundBody")}</p>
        <Link
          href="/fields"
          className="inline-flex items-center justify-center gap-2 min-h-[56px] px-6 py-3 rounded-2xl bg-[#235334] hover:bg-[#1A3E27] active:scale-95 text-[#FAF7EE] font-bold text-base transition-all shadow-sm"
        >
          <ArrowLeftIcon className="w-5 h-5 shrink-0" />
          <span>{t("backToFields")}</span>
        </Link>
      </div>
    );
  }

  if (errorMsg || !field) {
    return (
      <div className="flex flex-col gap-4 min-w-0">
        <ErrorNotice message={errorMsg ?? tRoot("apiErrors.generic")} onRetry={loadData} />
      </div>
    );
  }

  const fieldName = field.nickname?.trim()
    ? field.nickname.trim()
    : tFieldCard("fieldFallback", { id: field.id });
  const cropText = translateOptionValue(field.crop, tRoot);
  const stageText = translateOptionValue(
    field.growth_stage || tFieldCard("planningStage"),
    tRoot
  );
  const moistureDisplay = getFieldMoistureDisplay(
    conditions,
    conditionsError,
    tFieldStatus
  );

  const summary = summarizeIrrigationWeeks(logs, field.pump_flow_rate);
  const moistureTimeline = summarizeMoistureTimeline(sensorReadings, locale);
  const showLiters =
    typeof field.pump_flow_rate === "number" && field.pump_flow_rate > 0;

  const getEventSourceLabel = (eventSource?: string | null) => {
    if (eventSource === "farmer_tap") return t("sourceFarmerTap");
    if (eventSource === "manual_entry") return t("sourceManualEntry");
    if (eventSource === "sensor_detected") return t("sourceSensorDetected");
    return t("sourceRecorded");
  };

  const renderTrendBadge = () => {
    if (summary.comparison === "more") {
      return (
        <div className="inline-flex items-center gap-2 px-4 py-2.5 rounded-2xl bg-[#EFF6FF] border border-[#BAE6FD] text-[#0369A1] text-sm font-semibold">
          <DropIcon className="w-5 h-5 shrink-0" />
          <span className="break-words">{t("trendMore")}</span>
        </div>
      );
    }
    if (summary.comparison === "less") {
      return (
        <div className="inline-flex items-center gap-2 px-4 py-2.5 rounded-2xl bg-[#EAF5EB] border border-[#A3D9A5] text-[#1E5128] text-sm font-semibold">
          <CheckIcon className="w-5 h-5 shrink-0" />
          <span className="break-words">{t("trendLess")}</span>
        </div>
      );
    }
    if (summary.comparison === "same") {
      return (
        <div className="inline-flex items-center gap-2 px-4 py-2.5 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] text-[#1B2D21] text-sm font-semibold">
          <ClockIcon className="w-5 h-5 shrink-0 text-[#5F6E62]" />
          <span className="break-words">{t("trendSame")}</span>
        </div>
      );
    }
    return (
      <div className="inline-flex items-center gap-2 px-4 py-2.5 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] text-[#5F6E62] text-sm font-semibold">
        <AlertIcon className="w-4 h-4 shrink-0" />
        <span className="break-words">{t("trendNoEarlier")}</span>
      </div>
    );
  };

  return (
    <div className="flex flex-col gap-6 min-w-0">
      {/* Header card */}
      <section className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-4 min-w-0">
        <div className="flex items-center justify-between gap-3 flex-wrap">
          <Link
            href="/fields"
            className="inline-flex items-center justify-center gap-2 min-h-[56px] px-5 py-3 rounded-2xl bg-[#FAF7EE] hover:bg-[#EFEAD8] active:scale-95 text-[#235334] font-bold text-sm border border-[#DCD6C0] transition-all shrink-0"
          >
            <ArrowLeftIcon className="w-5 h-5 shrink-0" />
            <span>{t("backToFields")}</span>
          </Link>

          <span
            className={`inline-flex items-center gap-2 px-4 py-2 rounded-full border text-base font-bold ${moistureDisplay.badgeBg} ${moistureDisplay.badgeBorder} ${moistureDisplay.textColor}`}
          >
            <span aria-hidden="true">{moistureDisplay.icon}</span>
            <span>
              {moistureDisplay.moisturePercent !== null
                ? `${moistureDisplay.label} · ${formatNumber(moistureDisplay.moisturePercent, locale)}%`
                : moistureDisplay.label}
            </span>
          </span>
        </div>

        <div className="flex items-start gap-3 min-w-0">
          <div className="w-12 h-12 rounded-2xl bg-[#EAF5EB] border border-[#A3D9A5] flex items-center justify-center text-[#235334] shrink-0">
            <SproutIcon className="w-6 h-6" />
          </div>
          <div className="min-w-0 flex-1">
            <h1 className="text-xl sm:text-2xl font-bold text-[#1B2D21] break-words leading-tight">
              {fieldName}
            </h1>
            <p className="text-sm text-[#5F6E62] mt-1 break-words">
              {cropText} · {stageText}
            </p>
          </div>
        </div>
      </section>

      {/* Field information */}
      <FieldInfoCard field={field} conditions={conditions} locale={locale} />

      {/* Manage this field (phone only) */}
      <section className="md:hidden bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-4 min-w-0">
        <h2 className="text-xl font-semibold text-[#1B2D21] break-words">
          {t("manageTitle")}
        </h2>
        <FieldActions
          field={field}
          onReadingSaved={loadData}
          onLocationSaved={() => loadData()}
        />
      </section>

      {/* This week vs last week */}
      <section className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-4 min-w-0">
        <h2 className="text-xl font-semibold text-[#1B2D21] break-words">
          {t("weekComparisonTitle")}
        </h2>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 min-w-0">
          {/* This week tile */}
          <div className="rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] p-4 flex flex-col gap-1.5 min-w-0">
            <p className="text-sm font-semibold text-[#5F6E62]">{t("thisWeek")}</p>
            <p className="text-2xl font-bold text-[#1B2D21] break-words">
              {t("totalMinutes", {
                minutes: formatNumber(summary.thisWeek.totalMinutes, locale),
              })}
            </p>
            <p className="text-sm font-semibold text-[#235334]">
              {t("timesWatered", { count: summary.thisWeek.count })}
            </p>
            {showLiters && summary.thisWeek.totalLiters !== null && (
              <p className="text-sm text-[#5F6E62] break-words">
                {t("aboutLiters", {
                  liters: formatNumber(summary.thisWeek.totalLiters, locale),
                })}
              </p>
            )}
          </div>

          {/* Last week tile */}
          <div className="rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] p-4 flex flex-col gap-1.5 min-w-0">
            <p className="text-sm font-semibold text-[#5F6E62]">{t("lastWeek")}</p>
            <p className="text-2xl font-bold text-[#1B2D21] break-words">
              {t("totalMinutes", {
                minutes: formatNumber(summary.lastWeek.totalMinutes, locale),
              })}
            </p>
            <p className="text-sm font-semibold text-[#235334]">
              {t("timesWatered", { count: summary.lastWeek.count })}
            </p>
            {showLiters && summary.lastWeek.totalLiters !== null && (
              <p className="text-sm text-[#5F6E62] break-words">
                {t("aboutLiters", {
                  liters: formatNumber(summary.lastWeek.totalLiters, locale),
                })}
              </p>
            )}
          </div>
        </div>

        <div className="flex">{renderTrendBadge()}</div>
      </section>

      {/* Soil moisture, last 7 days */}
      <SoilMoistureChartCard
        timeline={moistureTimeline}
        locale={locale}
        historyError={historyError}
        onRetryHistory={retryHistory}
        dryLimit={conditions?.dry_limit}
        upperLimit={conditions?.upper_limit}
      />

      {/* Watering, last 7 days */}
      <WateringBarChartCard
        dailyBuckets={summary.thisWeekDaily}
        weekTotals={summary.thisWeek}
        showLiters={showLiters}
        locale={locale}
      />

      {/* Recent watering (last 7 days) */}
      <section className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-4 min-w-0">
        <div>
          <h2 className="text-xl font-semibold text-[#1B2D21] break-words">
            {t("recentTitle")}
          </h2>
          <p className="text-sm text-[#5F6E62] mt-0.5">{t("recentSubtitle")}</p>
        </div>

        {summary.recentLogs.length === 0 ? (
          <div className="flex items-center gap-3 py-4 text-sm font-medium text-[#5F6E62]">
            <div className="w-10 h-10 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-[#5F6E62] shrink-0">
              <ClockIcon className="w-5 h-5" />
            </div>
            <span className="break-words">{t("noRecentWatering")}</span>
          </div>
        ) : (
          <ul className="flex flex-col divide-y divide-[#F2EFE4]">
            {summary.recentLogs.map((log) => {
              const timestamp = log.started_at || log.irrigated_at || log.created_at;
              const logLiters = estimateLogLiters(log, field.pump_flow_rate);
              return (
                <li
                  key={log.id}
                  className="py-3 first:pt-1 last:pb-1 flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 min-w-0"
                >
                  <div className="min-w-0">
                    <p className="text-base font-semibold text-[#1B2D21] break-words">
                      {formatDate(timestamp, locale, "medium")} ·{" "}
                      {formatTime(timestamp, locale)}
                    </p>
                    <p className="text-sm text-[#5F6E62] mt-0.5 break-words">
                      {t("totalMinutes", {
                        minutes: formatNumber(log.duration_minutes, locale),
                      })}
                      {logLiters !== null
                        ? ` · ${t("aboutLiters", {
                            liters: formatNumber(logLiters, locale),
                          })}`
                        : ""}
                    </p>
                  </div>
                  <span className="self-start sm:self-center inline-flex items-center px-3 py-1 rounded-full text-xs font-semibold bg-[#FAF7EE] text-[#235334] border border-[#DCD6C0] shrink-0">
                    {getEventSourceLabel(log.event_source)}
                  </span>
                </li>
              );
            })}
          </ul>
        )}

        <p className="text-xs text-[#5F6E62] pt-2 border-t border-[#F2EFE4] break-words">
          {t("doneOnlyNote")}
        </p>
      </section>

      {/* Download report */}
      <DownloadReportCard field={field} />

      {/* Alert limits */}
      <AlertLimitsCard
        fieldId={field.id}
        settings={alertSettings}
        isLoading={alertSettingsLoading}
        loadError={alertSettingsError}
        onRetryLoad={retryAlertSettings}
        onUpdated={setAlertSettings}
        locale={locale}
      />
    </div>
  );
}
