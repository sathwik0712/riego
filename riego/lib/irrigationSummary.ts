import { formatDate } from "./format";
import { IrrigationLogEntry, SensorReading } from "./types";

export interface DailyIrrigationBucket {
  dayKey: string; // YYYY-MM-DD in Asia/Kolkata
  count: number;
  totalMinutes: number;
  totalLiters: number | null;
}

export interface WeekTotals {
  count: number;
  totalMinutes: number;
  totalLiters: number | null;
}

export type WeekComparison = "no_earlier" | "more" | "less" | "same";

export interface IrrigationSummaryResult {
  thisWeekDaily: DailyIrrigationBucket[];
  lastWeekDaily: DailyIrrigationBucket[];
  thisWeek: WeekTotals;
  lastWeek: WeekTotals;
  recentLogs: IrrigationLogEntry[];
  comparison: WeekComparison;
}

const IST_DAY_FORMATTER = new Intl.DateTimeFormat("en-CA", {
  timeZone: "Asia/Kolkata",
  year: "numeric",
  month: "2-digit",
  day: "2-digit",
});

/** Format a Date or ISO timestamp as YYYY-MM-DD in Asia/Kolkata. */
export function toIstDayKey(input: Date | string): string | null {
  const d = input instanceof Date ? input : new Date(input);
  if (isNaN(d.getTime())) return null;
  return IST_DAY_FORMATTER.format(d);
}

/** Return the last N IST calendar days as YYYY-MM-DD strings, oldest first. */
export function getLastNDaysIstKeys(days: number, now: Date = new Date()): string[] {
  const todayKey = toIstDayKey(now);
  if (!todayKey) return [];
  const [yearStr, monthStr, dayStr] = todayKey.split("-");
  const year = Number(yearStr);
  const month = Number(monthStr);
  const day = Number(dayStr);

  const keys: string[] = [];
  for (let offset = days - 1; offset >= 0; offset -= 1) {
    const dt = new Date(Date.UTC(year, month - 1, day - offset));
    const y = dt.getUTCFullYear();
    const m = String(dt.getUTCMonth() + 1).padStart(2, "0");
    const d = String(dt.getUTCDate()).padStart(2, "0");
    keys.push(`${y}-${m}-${d}`);
  }
  return keys;
}

/** Estimate litres for one log from water_liters or duration_minutes * pump_flow_rate. */
export function estimateLogLiters(
  log: IrrigationLogEntry,
  pumpFlowRate?: number | null
): number | null {
  if (
    typeof log.water_liters === "number" &&
    Number.isFinite(log.water_liters) &&
    log.water_liters >= 0
  ) {
    return Math.round(log.water_liters);
  }
  if (
    typeof pumpFlowRate === "number" &&
    Number.isFinite(pumpFlowRate) &&
    pumpFlowRate > 0 &&
    typeof log.duration_minutes === "number" &&
    Number.isFinite(log.duration_minutes) &&
    log.duration_minutes >= 0
  ) {
    return Math.round((log.duration_minutes / 60) * pumpFlowRate);
  }
  return null;
}

function summarizeBuckets(buckets: DailyIrrigationBucket[]): WeekTotals {
  let count = 0;
  let totalMinutes = 0;
  let litersSum = 0;
  let hasLiters = false;

  for (const b of buckets) {
    count += b.count;
    totalMinutes += b.totalMinutes;
    if (b.totalLiters !== null) {
      litersSum += b.totalLiters;
      hasLiters = true;
    }
  }

  return {
    count,
    totalMinutes,
    totalLiters: hasLiters ? litersSum : null,
  };
}

/** Group 14 days of irrigation logs into IST daily buckets, weekly totals, and recent 7-day logs. */
export function summarizeIrrigationWeeks(
  logs: IrrigationLogEntry[],
  pumpFlowRate?: number | null,
  now: Date = new Date()
): IrrigationSummaryResult {
  const keys14 = getLastNDaysIstKeys(14, now);
  const lastWeekKeys = keys14.slice(0, 7);
  const thisWeekKeys = keys14.slice(7, 14);
  const thisWeekSet = new Set(thisWeekKeys);

  const bucketMap = new Map<string, DailyIrrigationBucket>();
  for (const key of keys14) {
    bucketMap.set(key, {
      dayKey: key,
      count: 0,
      totalMinutes: 0,
      totalLiters: null,
    });
  }

  const recentLogs: IrrigationLogEntry[] = [];

  for (const log of logs) {
    const timestamp = log.started_at || log.irrigated_at || log.created_at;
    const dayKey = timestamp ? toIstDayKey(timestamp) : null;
    if (!dayKey) continue;

    const bucket = bucketMap.get(dayKey);
    if (!bucket) continue;

    const mins =
      typeof log.duration_minutes === "number" && Number.isFinite(log.duration_minutes)
        ? log.duration_minutes
        : 0;
    const liters = estimateLogLiters(log, pumpFlowRate);

    bucket.count += 1;
    bucket.totalMinutes += mins;
    if (liters !== null) {
      bucket.totalLiters = (bucket.totalLiters ?? 0) + liters;
    }

    if (thisWeekSet.has(dayKey)) {
      recentLogs.push(log);
    }
  }

  recentLogs.sort((a, b) => {
    const ta = new Date(a.started_at || a.irrigated_at || a.created_at).getTime();
    const tb = new Date(b.started_at || b.irrigated_at || b.created_at).getTime();
    if (tb !== ta) return tb - ta;
    return b.id - a.id;
  });

  const lastWeekDaily = lastWeekKeys.map((k) => bucketMap.get(k)!);
  const thisWeekDaily = thisWeekKeys.map((k) => bucketMap.get(k)!);

  const thisWeek = summarizeBuckets(thisWeekDaily);
  const lastWeek = summarizeBuckets(lastWeekDaily);

  let comparison: WeekComparison = "no_earlier";
  if (lastWeek.count > 0 && lastWeek.totalMinutes > 0) {
    const ratio = (thisWeek.totalMinutes - lastWeek.totalMinutes) / lastWeek.totalMinutes;
    if (Math.abs(ratio) <= 0.1) {
      comparison = "same";
    } else if (ratio > 0.1) {
      comparison = "more";
    } else {
      comparison = "less";
    }
  }

  return {
    thisWeekDaily,
    lastWeekDaily,
    thisWeek,
    lastWeek,
    recentLogs,
    comparison,
  };
}

export interface MoistureTimelinePoint {
  dayKey: string;
  label: string;
  moisture: number;
}

export type MoistureTrend = "wetter" | "drier" | "same";

export interface MoistureTimelineResult {
  points: MoistureTimelinePoint[];
  trend: MoistureTrend | null;
}

/** Group last 7 IST days of sensor/manual readings into daily averages and compute 7-day trend. */
export function summarizeMoistureTimeline(
  readings: SensorReading[],
  locale: string,
  now: Date = new Date()
): MoistureTimelineResult {
  const keys7 = getLastNDaysIstKeys(7, now);
  const buckets = new Map<string, number[]>();
  for (const key of keys7) {
    buckets.set(key, []);
  }

  for (const r of readings) {
    if (
      r.moisture_percent === null ||
      r.moisture_percent === undefined ||
      !Number.isFinite(r.moisture_percent)
    ) {
      continue;
    }
    const dayKey = toIstDayKey(r.time);
    if (!dayKey) continue;
    const list = buckets.get(dayKey);
    if (list) {
      list.push(r.moisture_percent);
    }
  }

  const points: MoistureTimelinePoint[] = [];
  for (const key of keys7) {
    const vals = buckets.get(key) ?? [];
    if (vals.length === 0) continue;
    const avg = Math.round(vals.reduce((s, v) => s + v, 0) / vals.length);
    points.push({
      dayKey: key,
      label: formatDate(`${key}T12:00:00Z`, locale, "shortWeekday"),
      moisture: avg,
    });
  }

  let trend: MoistureTrend | null = null;
  if (points.length >= 2) {
    const diff = points[points.length - 1].moisture - points[0].moisture;
    if (Math.abs(diff) <= 5) {
      trend = "same";
    } else if (diff > 5) {
      trend = "wetter";
    } else {
      trend = "drier";
    }
  }

  return { points, trend };
}
