import {
  estimateLogLiters,
  getLastNDaysIstKeys,
  toIstDayKey,
  WeekComparison,
} from "./irrigationSummary";
import {
  BackendAlert,
  BackendField,
  IrrigationLogEntry,
  SensorReading,
} from "./types";

export interface ReportFieldInfo {
  id: number;
  name: string;
  crop: string;
  growthStage: string;
  sowingDate: string | null;
  areaWithUnit: string;
  sensorDeviceId: string | null;
  pumpFlowRateLph: number | null;
  pumpFlowSourceLabel: string | null;
  locationText: string | null;
}

export interface ReportDailyRow {
  date: string; // YYYY-MM-DD (IST)
  averageMoisturePercent: number | null;
  readingsCount: number;
  timesWatered: number;
  minutesWatered: number;
  estimatedLiters: number | null;
}

export interface ReportMoistureSummary {
  min: number | null;
  max: number | null;
  average: number | null;
  latest: number | null;
  readingsCount: number;
  daysWithReadings: number;
}

export interface ReportWateringSummary {
  times: number;
  minutes: number;
  estimatedLiters: number | null;
  previousTimes: number;
  previousMinutes: number;
  previousEstimatedLiters: number | null;
  comparison: WeekComparison;
}

export interface ReportWateringItem {
  id: number;
  date: string;
  time: string;
  minutes: number;
  estimatedLiters: number | null;
  recordedBy: string;
}

export interface ReportAlertItem {
  id: number;
  type: string;
  severity: string;
  status: string;
  created: string;
  resolved: string | null;
}

export interface FieldReportData {
  field: ReportFieldInfo;
  days: number;
  periodStart: string;
  periodEnd: string;
  generatedAtIst: string;
  daily: ReportDailyRow[];
  moistureSummary: ReportMoistureSummary;
  wateringSummary: ReportWateringSummary;
  wateringList: ReportWateringItem[];
  alertsList: ReportAlertItem[];
  isMostlyEmpty: boolean;
}

const IST_TIME_FORMATTER = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Asia/Kolkata",
  hour: "2-digit",
  minute: "2-digit",
  hour12: false,
});

function formatIstTime(input: Date | string): string {
  const d = input instanceof Date ? input : new Date(input);
  if (Number.isNaN(d.getTime())) return "";
  return IST_TIME_FORMATTER.format(d);
}

function formatIstDateTime(input: Date | string): string {
  const day = toIstDayKey(input);
  const time = formatIstTime(input);
  if (!day) return "";
  return time ? `${day} ${time} IST` : day;
}

function formatPumpFlowSource(source?: string | null): string | null {
  if (source === "typed") return "You entered this";
  if (source === "estimated_from_hp") return "Estimated from horsepower";
  if (source === "default") return "Standard value used";
  return null;
}

function formatEventSource(eventSource?: string | null): string {
  if (eventSource === "farmer_tap") return "Farmer tap";
  if (eventSource === "manual_entry") return "Manual entry";
  if (eventSource === "sensor_detected") return "Sensor detected";
  return "Recorded";
}

function formatAlertType(alertType: string): string {
  if (alertType === "very_dry") return "Very dry";
  if (alertType === "sensor_offline") return "Sensor offline";
  if (alertType === "heavy_rain") return "Heavy rain";
  if (alertType === "session_due") return "Watering due";
  if (alertType === "over_watering") return "Over-watering";
  if (alertType === "drought_risk") return "Drought risk";
  return alertType.replace(/_/g, " ");
}

function formatTitleWord(value: string): string {
  if (!value) return "";
  return value.charAt(0).toUpperCase() + value.slice(1).toLowerCase();
}

/**
 * Pure builder for downloadable PDF and CSV field reports.
 * No browser APIs; all calendar grouping uses Asia/Kolkata (IST).
 */
export function buildFieldReportData(
  field: BackendField,
  readings: SensorReading[],
  logs: IrrigationLogEntry[],
  alerts: BackendAlert[],
  days: number,
  now: Date = new Date(),
  locationText: string | null = null
): FieldReportData {
  const safeDays = Math.max(1, Math.floor(days));
  const extendedKeys = getLastNDaysIstKeys(safeDays * 2, now);
  const previousKeys = extendedKeys.slice(0, safeDays);
  const periodKeys = extendedKeys.slice(safeDays);
  const periodSet = new Set(periodKeys);
  const previousSet = new Set(previousKeys);

  const periodStart = periodKeys[0] ?? toIstDayKey(now) ?? "";
  const periodEnd = periodKeys[periodKeys.length - 1] ?? periodStart;

  const hasValidDevice =
    Boolean(field.has_sensor) &&
    typeof field.device_id === "string" &&
    field.device_id.trim() !== "" &&
    field.device_id.trim() !== "null";

  const hasPumpFlow =
    typeof field.pump_flow_rate === "number" &&
    Number.isFinite(field.pump_flow_rate) &&
    field.pump_flow_rate > 0;

  const fieldInfo: ReportFieldInfo = {
    id: field.id,
    name: field.nickname?.trim() || field.name?.trim() || `Field ${field.id}`,
    crop: field.crop || "",
    growthStage: field.growth_stage || "",
    sowingDate: field.sowing_date || null,
    areaWithUnit:
      typeof field.area === "number" && Number.isFinite(field.area)
        ? `${field.area} ${field.area_unit || ""}`.trim()
        : "",
    sensorDeviceId: hasValidDevice ? field.device_id!.trim() : null,
    pumpFlowRateLph: hasPumpFlow ? field.pump_flow_rate! : null,
    pumpFlowSourceLabel: hasPumpFlow ? formatPumpFlowSource(field.pump_flow_source) : null,
    locationText: locationText?.trim() || null,
  };

  // Group sensor readings in period by IST day
  const moistureByDay = new Map<string, number[]>();
  for (const key of periodKeys) {
    moistureByDay.set(key, []);
  }

  const validReadingsInPeriod: Array<{ timeMs: number; value: number }> = [];
  for (const r of readings) {
    if (
      r.moisture_percent === null ||
      r.moisture_percent === undefined ||
      !Number.isFinite(r.moisture_percent)
    ) {
      continue;
    }
    const dayKey = toIstDayKey(r.time);
    if (!dayKey || !periodSet.has(dayKey)) continue;
    moistureByDay.get(dayKey)?.push(r.moisture_percent);
    const tMs = new Date(r.time).getTime();
    validReadingsInPeriod.push({
      timeMs: Number.isNaN(tMs) ? 0 : tMs,
      value: r.moisture_percent,
    });
  }

  let minMoisture: number | null = null;
  let maxMoisture: number | null = null;
  let sumMoisture = 0;
  let latestMoisture: number | null = null;
  let latestTimeMs = -Infinity;

  for (const r of validReadingsInPeriod) {
    if (minMoisture === null || r.value < minMoisture) minMoisture = r.value;
    if (maxMoisture === null || r.value > maxMoisture) maxMoisture = r.value;
    sumMoisture += r.value;
    if (r.timeMs >= latestTimeMs) {
      latestTimeMs = r.timeMs;
      latestMoisture = r.value;
    }
  }

  // Group irrigation logs in period and previous period
  const dailyWaterMap = new Map<
    string,
    { times: number; minutes: number; liters: number | null }
  >();
  for (const key of periodKeys) {
    dailyWaterMap.set(key, { times: 0, minutes: 0, liters: null });
  }

  const periodLogs: IrrigationLogEntry[] = [];
  let previousTimes = 0;
  let previousMinutes = 0;
  let previousLitersSum = 0;
  let hasPreviousLiters = false;

  for (const log of logs) {
    const timestamp = log.started_at || log.irrigated_at || log.created_at;
    const dayKey = timestamp ? toIstDayKey(timestamp) : null;
    if (!dayKey) continue;

    const mins =
      typeof log.duration_minutes === "number" && Number.isFinite(log.duration_minutes)
        ? log.duration_minutes
        : 0;
    const liters = estimateLogLiters(log, fieldInfo.pumpFlowRateLph);

    if (periodSet.has(dayKey)) {
      const bucket = dailyWaterMap.get(dayKey)!;
      bucket.times += 1;
      bucket.minutes += mins;
      if (liters !== null) {
        bucket.liters = (bucket.liters ?? 0) + liters;
      }
      periodLogs.push(log);
    } else if (previousSet.has(dayKey)) {
      previousTimes += 1;
      previousMinutes += mins;
      if (liters !== null) {
        previousLitersSum += liters;
        hasPreviousLiters = true;
      }
    }
  }

  periodLogs.sort((a, b) => {
    const ta = new Date(a.started_at || a.irrigated_at || a.created_at).getTime();
    const tb = new Date(b.started_at || b.irrigated_at || b.created_at).getTime();
    if (tb !== ta) return tb - ta;
    return b.id - a.id;
  });

  // Build daily rows
  let daysWithReadings = 0;
  let totalTimes = 0;
  let totalMinutes = 0;
  let totalLitersSum = 0;
  let hasPeriodLiters = false;

  const daily: ReportDailyRow[] = periodKeys.map((key) => {
    const mVals = moistureByDay.get(key) ?? [];
    const readingsCount = mVals.length;
    if (readingsCount > 0) daysWithReadings += 1;
    const avgMoisture =
      readingsCount > 0
        ? Math.round((mVals.reduce((s, v) => s + v, 0) / readingsCount) * 10) / 10
        : null;

    const w = dailyWaterMap.get(key)!;
    totalTimes += w.times;
    totalMinutes += w.minutes;
    if (w.liters !== null) {
      totalLitersSum += w.liters;
      hasPeriodLiters = true;
    }

    return {
      date: key,
      averageMoisturePercent: avgMoisture,
      readingsCount,
      timesWatered: w.times,
      minutesWatered: w.minutes,
      estimatedLiters: w.liters,
    };
  });

  let comparison: WeekComparison = "no_earlier";
  if (previousTimes > 0) {
    if (previousMinutes === 0) {
      comparison = totalMinutes > 0 ? "more" : "same";
    } else {
      const ratio = (totalMinutes - previousMinutes) / previousMinutes;
      if (Math.abs(ratio) <= 0.1) {
        comparison = "same";
      } else if (ratio > 0.1) {
        comparison = "more";
      } else {
        comparison = "less";
      }
    }
  }

  const wateringList: ReportWateringItem[] = periodLogs.map((log) => {
    const timestamp = log.started_at || log.irrigated_at || log.created_at;
    return {
      id: log.id,
      date: toIstDayKey(timestamp) ?? "",
      time: formatIstTime(timestamp),
      minutes:
        typeof log.duration_minutes === "number" && Number.isFinite(log.duration_minutes)
          ? log.duration_minutes
          : 0,
      estimatedLiters: estimateLogLiters(log, fieldInfo.pumpFlowRateLph),
      recordedBy: formatEventSource(log.event_source),
    };
  });

  // Filter alerts to this field and created in period
  const filteredAlerts = alerts
    .filter((alert) => {
      if (alert.field_id !== field.id) return false;
      const createdDay = toIstDayKey(alert.created_at);
      return Boolean(createdDay && periodSet.has(createdDay));
    })
    .sort((a, b) => {
      const ta = new Date(a.created_at).getTime();
      const tb = new Date(b.created_at).getTime();
      if (tb !== ta) return tb - ta;
      return b.id - a.id;
    });

  const alertsList: ReportAlertItem[] = filteredAlerts.map((alert) => ({
    id: alert.id,
    type: formatAlertType(alert.alert_type),
    severity: formatTitleWord(alert.severity),
    status: formatTitleWord(alert.status),
    created: formatIstDateTime(alert.created_at),
    resolved: alert.resolved_at ? formatIstDateTime(alert.resolved_at) : null,
  }));

  const moistureSummary: ReportMoistureSummary = {
    min: minMoisture !== null ? Math.round(minMoisture * 10) / 10 : null,
    max: maxMoisture !== null ? Math.round(maxMoisture * 10) / 10 : null,
    average:
      validReadingsInPeriod.length > 0
        ? Math.round((sumMoisture / validReadingsInPeriod.length) * 10) / 10
        : null,
    latest: latestMoisture !== null ? Math.round(latestMoisture * 10) / 10 : null,
    readingsCount: validReadingsInPeriod.length,
    daysWithReadings,
  };

  const wateringSummary: ReportWateringSummary = {
    times: totalTimes,
    minutes: totalMinutes,
    estimatedLiters: hasPeriodLiters ? totalLitersSum : null,
    previousTimes,
    previousMinutes,
    previousEstimatedLiters: hasPreviousLiters ? previousLitersSum : null,
    comparison,
  };

  const isMostlyEmpty =
    moistureSummary.readingsCount === 0 &&
    wateringList.length === 0 &&
    alertsList.length === 0;

  return {
    field: fieldInfo,
    days: safeDays,
    periodStart,
    periodEnd,
    generatedAtIst: formatIstDateTime(now),
    daily,
    moistureSummary,
    wateringSummary,
    wateringList,
    alertsList,
    isMostlyEmpty,
  };
}
