"use client";

// Moisture trend chart for desktop Home page
// Displays 7-day soil moisture history from real sensor data
// Color is not the only signal: uses distinct line styles (solid, dashed, dotted)
// Chart area fills remaining height with legend pinned at the bottom

import { useEffect, useState } from "react";
import { useTranslations } from "next-intl";
import { translateOptionValue } from "../lib/optionLabels";
import {
  CartesianGrid,
  Line,
  LineChart,
  ReferenceArea,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";
import { BackendField, MoistureDataPoint } from "../lib/types";
import { ClockIcon } from "./icons";

// One field's 7-day daily averages for the chart
interface FieldTrend {
  fieldId: number;
  name: string;
  crop: string;
  // One entry per day, oldest first
  dailyAverages: MoistureDataPoint[];
}

interface MoistureChartProps {
  // Already-computed daily averages per field
  fieldTrends: FieldTrend[];
  target: { min: number; max: number };
}

// Preset visual styles for field lines
const FIELD_STYLES = [
  { color: "#2E7D32", strokeDasharray: undefined, styleKey: "styleSolid" as const },
  { color: "#DC2626", strokeDasharray: "6 4", styleKey: "styleDashed" as const },
  { color: "#D97706", strokeDasharray: "2 3", styleKey: "styleDotted" as const },
];

export default function MoistureChart({
  fieldTrends,
  target,
}: MoistureChartProps) {
  const tRoot = useTranslations();
  const t = useTranslations("moistureChart");
  // Client mount flag to prevent SSR hydration discrepancies with Recharts
  const [isMounted, setIsMounted] = useState(false);
  useEffect(() => {
    setIsMounted(true);
  }, []);

  // Fields with at least 2 data points (minimum for a line)
  const validTrends = fieldTrends.filter((t) => t.dailyAverages.length >= 2);

  // If no field has enough data, show a placeholder message
  if (validTrends.length === 0) {
    return (
      <div className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col justify-center items-center h-full min-h-[200px] gap-3">
        <ClockIcon className="w-8 h-8 text-[#5F6E62]" />
        <p className="text-sm text-[#5F6E62] text-center">{t("notEnoughData")}</p>
      </div>
    );
  }

  // Build field configs with style metadata
  const configs = validTrends.map((trend, index) => {
    const style = FIELD_STYLES[index % FIELD_STYLES.length];
    return {
      fieldId: String(trend.fieldId),
      name: trend.name,
      crop: trend.crop,
      color: style.color,
      strokeDasharray: style.strokeDasharray,
      styleLabel: t(style.styleKey),
    };
  });

  // Transform data points into Recharts row structure: [{ date: "Nov 9", "1": 80, "2": 45 }]
  // All fields share the same date labels; use the longest trend for dates
  const longestTrend = validTrends.reduce((a, b) =>
    a.dailyAverages.length >= b.dailyAverages.length ? a : b
  );
  const chartData = longestTrend.dailyAverages.map((point, index) => {
    const row: Record<string, string | number> = { date: point.date };
    validTrends.forEach((t) => {
      row[String(t.fieldId)] = t.dailyAverages[index]?.moisture ?? 0;
    });
    return row;
  });

  return (
    <div className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col justify-between h-full">
      {/* Header */}
      <div>
        <h3 className="text-xl font-semibold text-[#1B2D21] leading-tight">
          {t("title")}
        </h3>
        <p className="text-sm text-[#5F6E62] mt-0.5">{t("subtitle")}</p>
      </div>

      {/* Chart container grows to fill remaining height */}
      <div className="w-full flex-1 min-h-[300px] mt-4 mb-2">
        {isMounted ? (
          <ResponsiveContainer width="100%" height="100%">
            <LineChart
              data={chartData}
              margin={{ top: 12, right: 12, left: -16, bottom: 0 }}
            >
              <CartesianGrid
                strokeDasharray="3 3"
                stroke="#F2EFE4"
                vertical={false}
              />
              <XAxis
                dataKey="date"
                stroke="#5F6E62"
                tick={{ fill: "#5F6E62", fontSize: 12 }}
                tickLine={false}
                axisLine={{ stroke: "#DCD6C0" }}
              />
              <YAxis
                domain={[0, 100]}
                ticks={[0, 20, 40, 60, 80, 100]}
                tickFormatter={(val) => `${val}%`}
                stroke="#5F6E62"
                tick={{ fill: "#5F6E62", fontSize: 12 }}
                tickLine={false}
                axisLine={{ stroke: "#DCD6C0" }}
              />
              <Tooltip
                contentStyle={{
                  backgroundColor: "#FFFFFF",
                  borderColor: "#DCD6C0",
                  borderRadius: "1rem",
                  boxShadow: "0 2px 8px rgba(0,0,0,0.06)",
                  fontSize: "0.875rem",
                }}
                formatter={(val: any, name: any) => {
                  const cfg = configs.find((c) => c.fieldId === name);
                  return [`${val}%`, cfg ? `${cfg.name} (${translateOptionValue(cfg.crop, tRoot)})` : name];
                }}
              />
              {/* Shaded target moisture band */}
              <ReferenceArea
                y1={target.min}
                y2={target.max}
                fill="#2E7D32"
                fillOpacity={0.08}
                label={{
                  value: t("targetRange", { min: target.min, max: target.max }),
                  position: "insideTopRight",
                  fill: "#5F6E62",
                  fontSize: 12,
                }}
              />
              {configs.map((cfg) => (
                <Line
                  key={cfg.fieldId}
                  type="monotone"
                  dataKey={cfg.fieldId}
                  name={cfg.fieldId}
                  stroke={cfg.color}
                  strokeWidth={2.5}
                  strokeDasharray={cfg.strokeDasharray}
                  dot={{ r: 3, fill: cfg.color }}
                  activeDot={{ r: 5 }}
                />
              ))}
            </LineChart>
          </ResponsiveContainer>
        ) : (
          <div className="w-full h-full flex items-center justify-center text-sm text-[#5F6E62]">
            {t("loading")}
          </div>
        )}
      </div>

      {/* Legend pinned at the bottom of the card */}
      <div className="flex flex-wrap items-center justify-center gap-6 pt-3 border-t border-[#F2EFE4] mt-auto">
        {configs.map((cfg) => (
          <div
            key={cfg.fieldId}
            className="flex items-center gap-2 text-sm text-[#1B2D21]"
          >
            <svg className="w-6 h-3" aria-hidden="true">
              <line
                x1="0"
                y1="6"
                x2="24"
                y2="6"
                stroke={cfg.color}
                strokeWidth="3"
                strokeDasharray={cfg.strokeDasharray}
              />
            </svg>
            <span className="font-semibold">{cfg.name}</span>
            <span className="text-[#5F6E62]">({translateOptionValue(cfg.crop, tRoot)})</span>
            <span className="text-xs font-medium text-[#5F6E62] bg-[#F4F1E8] px-1.5 py-0.5 rounded border border-[#DCD6C0]">
              {cfg.styleLabel}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
}
