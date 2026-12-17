"use client";

import { useEffect, useState } from "react";
import { useTranslations } from "next-intl";
import {
  Bar,
  BarChart,
  CartesianGrid,
  LabelList,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  XAxis,
  YAxis,
} from "recharts";
import { formatDate, formatNumber } from "../lib/format";
import {
  DailyIrrigationBucket,
  MoistureTimelineResult,
  WeekTotals,
} from "../lib/irrigationSummary";
import ErrorNotice from "./ErrorNotice";
import { AlertIcon, CheckIcon, ClockIcon, DropIcon } from "./icons";

function useMountedAndReducedMotion() {
  const [isMounted, setIsMounted] = useState(false);
  const [reducedMotion, setReducedMotion] = useState(false);

  useEffect(() => {
    let cancelled = false;
    const mq = window.matchMedia("(prefers-reduced-motion: reduce)");
    const updateMotion = () => setReducedMotion(mq.matches);

    Promise.resolve().then(() => {
      if (!cancelled) {
        setIsMounted(true);
        setReducedMotion(mq.matches);
      }
    });

    mq.addEventListener("change", updateMotion);
    return () => {
      cancelled = true;
      mq.removeEventListener("change", updateMotion);
    };
  }, []);

  return { isMounted, reducedMotion };
}

interface SoilMoistureChartCardProps {
  timeline: MoistureTimelineResult;
  locale: string;
  historyError: string | null;
  onRetryHistory: () => void;
  dryLimit?: number | null;
  upperLimit?: number | null;
}

export function SoilMoistureChartCard({
  timeline,
  locale,
  historyError,
  onRetryHistory,
  dryLimit,
  upperLimit,
}: SoilMoistureChartCardProps) {
  const t = useTranslations("fieldDetail");
  const { isMounted, reducedMotion } = useMountedAndReducedMotion();
  const { points, trend } = timeline;
  const low =
    typeof dryLimit === "number" && Number.isFinite(dryLimit)
      ? Math.round(dryLimit)
      : 30;
  const high =
    typeof upperLimit === "number" && Number.isFinite(upperLimit)
      ? Math.round(upperLimit)
      : 60;

  const trendText =
    trend === "wetter"
      ? t("moistureTrendWetter")
      : trend === "drier"
      ? t("moistureTrendDrier")
      : t("moistureTrendSame");

  const renderTrendLine = () => {
    if (!trend) return null;
    if (trend === "wetter") {
      return (
        <div className="inline-flex items-center gap-2 px-3.5 py-2 rounded-2xl bg-[#EAF5EB] border border-[#A3D9A5] text-[#1E5128] text-sm font-semibold self-start">
          <DropIcon className="w-4 h-4 shrink-0" />
          <span className="break-words">{trendText}</span>
        </div>
      );
    }
    if (trend === "drier") {
      return (
        <div className="inline-flex items-center gap-2 px-3.5 py-2 rounded-2xl bg-[#FEE2E2] border border-[#FCA5A5] text-[#991B1B] text-sm font-semibold self-start">
          <AlertIcon className="w-4 h-4 shrink-0" />
          <span className="break-words">{trendText}</span>
        </div>
      );
    }
    return (
      <div className="inline-flex items-center gap-2 px-3.5 py-2 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] text-[#1B2D21] text-sm font-semibold self-start">
        <CheckIcon className="w-4 h-4 shrink-0 text-[#235334]" />
        <span className="break-words">{trendText}</span>
      </div>
    );
  };

  return (
    <section className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-4 min-w-0">
      <h2 className="text-xl font-semibold text-[#1B2D21] break-words">
        {t("moistureChartTitle")}
      </h2>

      {historyError ? (
        <ErrorNotice message={historyError} onRetry={onRetryHistory} />
      ) : points.length < 2 ? (
        <div className="flex items-center gap-3 py-4 text-sm font-medium text-[#5F6E62]">
          <div className="w-10 h-10 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-[#5F6E62] shrink-0">
            <ClockIcon className="w-5 h-5" />
          </div>
          <span className="break-words">{t("moistureNotEnough")}</span>
        </div>
      ) : (
        <>
          {renderTrendLine()}

          <div
            role="img"
            aria-label={trendText}
            className="w-full h-[220px] min-w-0"
          >
            {isMounted && (
              <ResponsiveContainer width="100%" height="100%">
                <LineChart
                  data={points}
                  margin={{ top: 22, right: 16, left: -12, bottom: 4 }}
                >
                  <ReferenceArea y1={0} y2={low} fill="#FEE2E2" fillOpacity={0.6} />
                  <ReferenceArea y1={low} y2={high} fill="#FEF3C7" fillOpacity={0.6} />
                  <ReferenceArea y1={high} y2={100} fill="#EAF5EB" fillOpacity={0.7} />
                  <CartesianGrid
                    strokeDasharray="3 3"
                    stroke="#DCD6C0"
                    vertical={false}
                  />
                  <XAxis
                    dataKey="label"
                    interval={0}
                    stroke="#5F6E62"
                    tick={{ fill: "#5F6E62", fontSize: 12 }}
                    tickLine={false}
                    axisLine={{ stroke: "#DCD6C0" }}
                  />
                  <YAxis
                    domain={[0, 100]}
                    ticks={[0, low, high, 100]}
                    tickFormatter={(val) => `${formatNumber(Number(val), locale)}%`}
                    stroke="#5F6E62"
                    tick={{ fill: "#5F6E62", fontSize: 12 }}
                    tickLine={false}
                    axisLine={{ stroke: "#DCD6C0" }}
                    width={46}
                  />
                  <Line
                    type="monotone"
                    dataKey="moisture"
                    stroke="#235334"
                    strokeWidth={3}
                    dot={{ r: 4, fill: "#235334", stroke: "#FFFFFF", strokeWidth: 2 }}
                    activeDot={{ r: 6, fill: "#235334" }}
                    isAnimationActive={!reducedMotion}
                  >
                    <LabelList
                      dataKey="moisture"
                      content={(props) => {
                        const { x, y, value, index } = props;
                        if (index !== points.length - 1) return null;
                        if (typeof x !== "number" || typeof y !== "number") return null;
                        return (
                          <text
                            x={x}
                            y={y - 10}
                            textAnchor="end"
                            fill="#1B2D21"
                            fontSize={12}
                            fontWeight={700}
                          >
                            {`${formatNumber(Number(value), locale)}%`}
                          </text>
                        );
                      }}
                    />
                  </Line>
                </LineChart>
              </ResponsiveContainer>
            )}
          </div>

          {/* Legend: icon + word for each moisture band */}
          <div className="flex flex-wrap items-center gap-2 pt-1">
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#FEE2E2] text-[#991B1B] border border-[#FCA5A5]">
              <span aria-hidden="true">!</span>
              <span>{t("bandDry", { low: formatNumber(low, locale) })}</span>
            </span>
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#FEF3C7] text-[#92400E] border border-[#FCD34D]">
              <span aria-hidden="true">⚠</span>
              <span>{t("bandOkay", { low: formatNumber(low, locale), high: formatNumber(high, locale) })}</span>
            </span>
            <span className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full text-xs font-semibold bg-[#EAF5EB] text-[#1E5128] border border-[#A3D9A5]">
              <span aria-hidden="true">✓</span>
              <span>{t("bandGood", { high: formatNumber(high, locale) })}</span>
            </span>
          </div>
        </>
      )}
    </section>
  );
}

interface WateringBarChartCardProps {
  dailyBuckets: DailyIrrigationBucket[];
  weekTotals: WeekTotals;
  showLiters: boolean;
  locale: string;
}

export function WateringBarChartCard({
  dailyBuckets,
  weekTotals,
  showLiters,
  locale,
}: WateringBarChartCardProps) {
  const t = useTranslations("fieldDetail");
  const { isMounted, reducedMotion } = useMountedAndReducedMotion();

  const barData = dailyBuckets.map((b) => ({
    dayKey: b.dayKey,
    label: formatDate(`${b.dayKey}T12:00:00Z`, locale, "shortWeekday"),
    minutes: b.totalMinutes,
  }));

  const daysWatered = dailyBuckets.filter((b) => b.count > 0).length;
  const maxMinutes = Math.max(10, ...barData.map((d) => d.minutes));

  const ariaSummary = t("wateringSummaryAria", {
    minutes: formatNumber(weekTotals.totalMinutes, locale),
    days: daysWatered,
  });

  return (
    <section className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-4 min-w-0">
      <h2 className="text-xl font-semibold text-[#1B2D21] break-words">
        {t("wateringChartTitle")}
      </h2>

      {weekTotals.count === 0 ? (
        <div className="flex items-center gap-3 py-4 text-sm font-medium text-[#5F6E62]">
          <div className="w-10 h-10 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-[#5F6E62] shrink-0">
            <ClockIcon className="w-5 h-5" />
          </div>
          <span className="break-words">{t("noRecentWatering")}</span>
        </div>
      ) : (
        <>
          <div
            role="img"
            aria-label={ariaSummary}
            className="w-full h-[220px] min-w-0"
          >
            {isMounted && (
              <ResponsiveContainer width="100%" height="100%">
                <BarChart
                  data={barData}
                  margin={{ top: 22, right: 8, left: -12, bottom: 4 }}
                >
                  <CartesianGrid
                    strokeDasharray="3 3"
                    stroke="#F2EFE4"
                    vertical={false}
                  />
                  <XAxis
                    dataKey="label"
                    interval={0}
                    stroke="#5F6E62"
                    tick={{ fill: "#5F6E62", fontSize: 12 }}
                    tickLine={false}
                    axisLine={{ stroke: "#DCD6C0" }}
                  />
                  <YAxis
                    domain={[0, Math.ceil(maxMinutes * 1.15)]}
                    allowDecimals={false}
                    tickFormatter={(val) => formatNumber(Number(val), locale)}
                    stroke="#5F6E62"
                    tick={{ fill: "#5F6E62", fontSize: 12 }}
                    tickLine={false}
                    axisLine={{ stroke: "#DCD6C0" }}
                    width={38}
                  />
                  <Bar
                    dataKey="minutes"
                    fill="#235334"
                    radius={[6, 6, 0, 0]}
                    isAnimationActive={!reducedMotion}
                  >
                    <LabelList
                      dataKey="minutes"
                      content={(props) => {
                        const { x, y, width, value } = props;
                        if (
                          typeof x !== "number" ||
                          typeof y !== "number" ||
                          typeof width !== "number"
                        ) {
                          return null;
                        }
                        return (
                          <text
                            x={x + width / 2}
                            y={y - 6}
                            textAnchor="middle"
                            fill="#1B2D21"
                            fontSize={12}
                            fontWeight={600}
                          >
                            {formatNumber(Number(value ?? 0), locale)}
                          </text>
                        );
                      }}
                    />
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>

          <p className="text-sm font-semibold text-[#235334] break-words">
            {t("totalMinutes", {
              minutes: formatNumber(weekTotals.totalMinutes, locale),
            })}
            {showLiters && weekTotals.totalLiters !== null
              ? ` · ${t("aboutLiters", {
                  liters: formatNumber(weekTotals.totalLiters, locale),
                })}`
              : ""}
          </p>
        </>
      )}
    </section>
  );
}
