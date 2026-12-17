"use client";

// SummaryTiles — desktop-only stats row (hidden on phone & tablet)
// Compact layout: p-5 padding, 48px icon box, text-4xl big number, label, and exactly one helper line
// Now computed from real backend data where possible; sample-only values are marked with comments

import { AlertsResponse, FieldConditions, BackendField } from "../lib/types";
import { getFieldMoistureDisplay } from "../lib/fieldStatus";
import { useTranslations } from "next-intl";
import { AlertIcon, BellIcon, CheckIcon, ClockIcon, CloudRainIcon, DropIcon, SensorOfflineIcon, SignalIcon } from "./icons";
import Sparkline from "./Sparkline";

interface SummaryTilesProps {
  fields: BackendField[];
  conditionsByFieldId: Record<number, FieldConditions>;
  // Daily moisture averages for the sparkline (one per day, oldest first)
  moistureTrend?: number[];
  alertsData?: AlertsResponse | null;
  isLoading?: boolean;
}

export default function SummaryTiles({
  fields,
  conditionsByFieldId,
  moistureTrend,
  alertsData,
  isLoading = false,
}: SummaryTilesProps) {
  const tAlerts = useTranslations("alerts");
  const t = useTranslations("summaryTiles");
  // ── Tile 1: Average Moisture — computed from real conditions ──
  const fieldsWithMoisture = fields
    .map((f) => conditionsByFieldId[f.id]?.soil_moisture?.moisture_percent)
    .filter((v): v is number => v !== null && v !== undefined);

  const dryLimits = fields
    .map((f) => conditionsByFieldId[f.id]?.dry_limit)
    .filter((v): v is number => typeof v === "number" && Number.isFinite(v));
  const upperLimits = fields
    .map((f) => conditionsByFieldId[f.id]?.upper_limit)
    .filter((v): v is number => typeof v === "number" && Number.isFinite(v));

  const targetMin =
    dryLimits.length > 0
      ? Math.round(dryLimits.reduce((s, v) => s + v, 0) / dryLimits.length)
      : 40;
  const targetMax =
    upperLimits.length > 0
      ? Math.round(upperLimits.reduce((s, v) => s + v, 0) / upperLimits.length)
      : 70;

  const averageMoisture =
    fieldsWithMoisture.length > 0
      ? Math.round(fieldsWithMoisture.reduce((s, v) => s + v, 0) / fieldsWithMoisture.length)
      : 0;
  const moistureLow = averageMoisture < targetMin;

  // Sparkline: use real trend if available, otherwise a flat line
  const sparkData = moistureTrend && moistureTrend.length >= 2 ? moistureTrend : [averageMoisture];

  // ── Tile 2: Rain — real weather from the first field's conditions ──
  const firstConditions = fields.length > 0 ? conditionsByFieldId[fields[0].id] : null;
  const rainExpectedSoon = firstConditions?.weather?.rain_expected_soon ?? false;
  const rainTotalMm = firstConditions?.weather?.rain_total_mm_next_2_days ?? 0;
  // Show "Rain expected" or "Rain-safe" based on actual forecast
  const rainStatusText = rainExpectedSoon ? t("rainExpected") : t("rainSafe");
  const rainStatusColor = rainExpectedSoon
    ? "bg-[#FEF3C7] text-[#92400E] border-[#FCD34D]"
    : "bg-[#EFF6FF] text-[#0369A1] border-[#BAE6FD]";

  // ── Tile 3: Active Alerts — real count from GET /alerts ──
  const activeAlerts = alertsData?.active_count ?? 0;
  const hasAlerts = activeAlerts > 0;
  const activeItems = (alertsData?.alerts ?? []).filter((a) => a.status === "active");
  const urgentCount = activeItems.filter((a) => a.severity === "critical").length;
  const warningCount = activeItems.filter((a) => a.severity === "warning").length;
  // Any other severity (including "info" and unknown values) defaults to Info
  const infoCount = activeItems.filter(
    (a) => a.severity !== "critical" && a.severity !== "warning"
  ).length;
  const alertBreakdownParts: string[] = [];
  if (urgentCount > 0) alertBreakdownParts.push(`${urgentCount} ${tAlerts("tileUrgent")}`);
  if (warningCount > 0) alertBreakdownParts.push(`${warningCount} ${tAlerts("tileWarning")}`);
  if (infoCount > 0) alertBreakdownParts.push(`${infoCount} ${tAlerts("tileInfo")}`);
  const alertHelperText =
    alertBreakdownParts.length > 0
      ? alertBreakdownParts.join(" · ")
      : tAlerts("tileAllClear");

  // ── Tile 4: Sensors Online — computed from real fields ──
  const sensorsTotal = fields.filter((f) => f.has_sensor).length;
  const sensorsOnline = fields.filter((f) => {
    if (!f.has_sensor) return false;
    const c = conditionsByFieldId[f.id];
    // Online if we have a reading and it is not stale
    return c && c.soil_moisture?.status !== "stale" && c.soil_moisture?.status !== "no_data";
  }).length;
  const sensorsOffline = sensorsTotal - sensorsOnline;

  return (
    // Hidden on phone & tablet; 4-column grid on desktop only with gap-4
    <section
      aria-label={t("ariaLabel")}
      className="hidden lg:grid lg:grid-cols-4 gap-4"
    >
      {/* ── Tile 1: Average Moisture (blue-green accent) ───────────────── */}
      <div className="h-full flex flex-col justify-between bg-white rounded-3xl p-5 shadow-sm border border-[#DCD6C0] border-t-4 border-t-[#0E7490] hover:shadow-md transition-shadow">
        {/* Top row: 48px icon box + sparkline */}
        <div className="flex items-center justify-between">
          <div className="w-12 h-12 rounded-2xl bg-[#ECFEFF] flex items-center justify-center text-[#0E7490] shrink-0">
            <DropIcon className="w-6 h-6" />
          </div>
          {sparkData.length >= 2 && (
            <Sparkline
              data={sparkData}
              width={96}
              height={32}
              color="#0E7490"
              min={0}
              max={100}
            />
          )}
        </div>

        {/* Big number + Low badge */}
        <div className="flex items-baseline gap-2 mt-2.5">
          <span className="text-4xl font-bold text-[#1B2D21]">
            {averageMoisture}%
          </span>
          {moistureLow && (
            <span className="text-sm font-semibold text-[#DC2626] bg-[#FEE2E2] px-2.5 py-0.5 rounded-full border border-[#FCA5A5]">
              {t("low")}
            </span>
          )}
        </div>

        {/* Label & helper line */}
        <div className="mt-1.5">
          <p className="text-base font-semibold text-[#1B2D21]">{t("averageMoisture")}</p>
          <p className="text-sm text-[#5F6E62] mt-0.5">
            {t("targetRange", { min: targetMin, max: targetMax })}
          </p>
        </div>
      </div>

      {/* ── Tile 2: Rain (sky-blue accent) — real weather data ─────────── */}
      <div className="h-full flex flex-col justify-between bg-white rounded-3xl p-5 shadow-sm border border-[#DCD6C0] border-t-4 border-t-[#0369A1] hover:shadow-md transition-shadow">
        <div className="flex items-center justify-between">
          <div className="w-12 h-12 rounded-2xl bg-[#EFF6FF] flex items-center justify-center text-[#0369A1] shrink-0">
            <CloudRainIcon className="w-6 h-6" />
          </div>
          <span className={`text-sm font-semibold px-3 py-1 rounded-full border ${rainStatusColor}`}>
            {rainStatusText}
          </span>
        </div>

        <div className="flex items-baseline gap-2 mt-2.5">
          <span className="text-4xl font-bold text-[#1B2D21]">
            {rainTotalMm > 0 ? `${rainTotalMm.toFixed(0)} mm` : "0 mm"}
          </span>
        </div>

        <div className="mt-1.5">
          <p className="text-base font-semibold text-[#1B2D21]">{t("rainForecast")}</p>
          <p className="text-sm text-[#5F6E62] mt-0.5">{t("next2Days")}</p>
        </div>
      </div>

      {/* ── Tile 3: Active Alerts (amber accent) — real alerts ─────────── */}
      <div className="h-full flex flex-col justify-between bg-white rounded-3xl p-5 shadow-sm border border-[#DCD6C0] border-t-4 border-t-[#D97706] hover:shadow-md transition-shadow">
        <div className="flex items-center justify-between">
          <div className="w-12 h-12 rounded-2xl bg-[#FFFBEB] flex items-center justify-center text-[#D97706] shrink-0">
            <BellIcon className="w-6 h-6" />
          </div>
          {hasAlerts && (
            <span className="text-sm font-semibold text-[#92400E] bg-[#FEF3C7] px-3 py-1 rounded-full border border-[#FCD34D]">
              {t("check")}
            </span>
          )}
        </div>

        <div className="flex items-baseline gap-2 mt-2.5">
          <span className="text-4xl font-bold text-[#1B2D21]">{activeAlerts}</span>
        </div>

        <div className="mt-1.5">
          <p className="text-base font-semibold text-[#1B2D21]">{tAlerts("tileTitle")}</p>
          <p className="text-sm text-[#5F6E62] mt-0.5">{alertHelperText}</p>
        </div>
      </div>

      {/* ── Tile 4: Sensors Online — computed from real fields ── */}
      <div
        className={`h-full flex flex-col justify-between bg-white rounded-3xl p-5 shadow-sm border border-[#DCD6C0] border-t-4 hover:shadow-md transition-shadow ${
          isLoading || sensorsTotal === 0
            ? "border-t-[#DCD6C0]"
            : sensorsOffline > 0
              ? "border-t-[#D97706]"
              : "border-t-[#16A34A]"
        }`}
      >
        <div className="flex items-center justify-between">
          <div
            className={`w-12 h-12 rounded-2xl flex items-center justify-center shrink-0 ${
              isLoading || sensorsTotal === 0
                ? "bg-[#FAF7EE] text-[#5F6E62]"
                : sensorsOffline > 0
                  ? "bg-[#FFFBEB] text-[#D97706]"
                  : "bg-[#F0FDF4] text-[#16A34A]"
            }`}
          >
            {isLoading ? (
              <ClockIcon className="w-6 h-6" />
            ) : sensorsTotal === 0 ? (
              <SensorOfflineIcon className="w-6 h-6" />
            ) : (
              <SignalIcon className="w-6 h-6" />
            )}
          </div>
          <span
            className={`inline-flex items-center gap-1.5 text-sm font-semibold px-3 py-1 rounded-full border ${
              isLoading || sensorsTotal === 0
                ? "bg-[#FAF7EE] text-[#5F6E62] border-[#DCD6C0]"
                : sensorsOffline > 0
                  ? "bg-[#FEF3C7] text-[#92400E] border-[#FCD34D]"
                  : "bg-[#EAF5EB] text-[#1E5128] border-[#A3D9A5]"
            }`}
          >
            {isLoading ? (
              <>
                <ClockIcon className="w-3.5 h-3.5 shrink-0" />
                <span>{t("loadingSensors")}</span>
              </>
            ) : sensorsTotal === 0 ? (
              <>
                <SensorOfflineIcon className="w-3.5 h-3.5 shrink-0" />
                <span>{t("noSensors")}</span>
              </>
            ) : sensorsOffline > 0 ? (
              <>
                <AlertIcon className="w-3.5 h-3.5 shrink-0" />
                <span>{t("offlineCount", { count: sensorsOffline })}</span>
              </>
            ) : (
              <>
                <CheckIcon className="w-3.5 h-3.5 shrink-0" />
                <span>{t("allOnline")}</span>
              </>
            )}
          </span>
        </div>

        <div className="flex items-baseline gap-2 mt-2.5">
          <span className="text-4xl font-bold text-[#1B2D21]">
            {isLoading ? "—" : sensorsTotal === 0 ? t("noSensors") : `${sensorsOnline} / ${sensorsTotal}`}
          </span>
        </div>

        <div className="mt-1.5">
          <p className="text-base font-semibold text-[#1B2D21]">{t("sensorsOnline")}</p>
          <p className="text-sm text-[#5F6E62] mt-0.5">
            {isLoading
              ? t("loadingSensorsHelper")
              : sensorsTotal === 0
                ? t("noSensorsHelper")
                : sensorsOffline > 0
                  ? t("offlineCount", { count: sensorsOffline })
                  : t("allOnline")}
          </p>
        </div>
      </div>
    </section>
  );
}
