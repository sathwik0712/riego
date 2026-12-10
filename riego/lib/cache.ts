// lib/cache.ts
// Saves and loads dashboard data in localStorage so the app shows something
// even when the backend cannot be reached (e.g. offline or server stopped).
// Also tracks per-session done state keyed by field id + slot start time.
// All reads and writes are wrapped in try/catch — a storage failure never crashes the page.

import { FieldExplanation, IrrigationLogEntry, SensorReading } from "./types";
import { clearSpeechCache } from "./useSpeech";

const CACHE_KEY = "riego_dashboard_v1";
const EXPLAIN_CACHE_TTL_MS = 2 * 60 * 1000;
const FIELD_DETAIL_CACHE_TTL_MS = 2 * 60 * 1000;
const explanationMemoryCache = new Map<
  string,
  { data: FieldExplanation; cachedAt: number }
>();
const fieldLogsMemoryCache = new Map<
  number,
  { logs: IrrigationLogEntry[]; cachedAt: number }
>();
const sensorHistoryMemoryCache = new Map<
  number,
  { readings: SensorReading[]; cachedAt: number }
>();

export function getCachedFieldLogs(fieldId: number): IrrigationLogEntry[] | null {
  const entry = fieldLogsMemoryCache.get(fieldId);
  if (!entry) return null;
  if (Date.now() - entry.cachedAt >= FIELD_DETAIL_CACHE_TTL_MS) {
    fieldLogsMemoryCache.delete(fieldId);
    return null;
  }
  return entry.logs;
}

export function setCachedFieldLogs(
  fieldId: number,
  logs: IrrigationLogEntry[]
): void {
  fieldLogsMemoryCache.set(fieldId, { logs, cachedAt: Date.now() });
}

export function getCachedSensorHistory(fieldId: number): SensorReading[] | null {
  const entry = sensorHistoryMemoryCache.get(fieldId);
  if (!entry) return null;
  if (Date.now() - entry.cachedAt >= FIELD_DETAIL_CACHE_TTL_MS) {
    sensorHistoryMemoryCache.delete(fieldId);
    return null;
  }
  return entry.readings;
}

export function setCachedSensorHistory(
  fieldId: number,
  readings: SensorReading[]
): void {
  sensorHistoryMemoryCache.set(fieldId, { readings, cachedAt: Date.now() });
}

export function getCachedExplanation(
  fieldId: number,
  language: string
): FieldExplanation | null {
  const key = `${fieldId}:${language}`;
  const entry = explanationMemoryCache.get(key);
  if (!entry) return null;
  if (Date.now() - entry.cachedAt >= EXPLAIN_CACHE_TTL_MS) {
    explanationMemoryCache.delete(key);
    return null;
  }
  return entry.data;
}

export function setCachedExplanation(
  fieldId: number,
  language: string,
  data: FieldExplanation
): void {
  explanationMemoryCache.set(`${fieldId}:${language}`, {
    data,
    cachedAt: Date.now(),
  });
}

export function clearFieldExplanationCache(fieldId: number): void {
  explanationMemoryCache.delete(`${fieldId}:en`);
  explanationMemoryCache.delete(`${fieldId}:hi`);
  explanationMemoryCache.delete(`${fieldId}:kn`);
  fieldLogsMemoryCache.delete(fieldId);
  sensorHistoryMemoryCache.delete(fieldId);
}

// Shape of what we store in localStorage
export interface DashboardCache {
  savedAt: string; // ISO timestamp so we can display "last saved N minutes ago" if needed
  fields: import("./types").BackendField[];
  conditionsByFieldId: Record<number, import("./types").FieldConditions>;
  alertsData?: import("./types").AlertsResponse;
}

/** Save dashboard data. Silently ignores quota or security errors. */
export function saveDashboardCache(data: DashboardCache): void {
  try {
    // Ensure device_key is never cached even if present in BackendField objects
    const sanitizedFields = data.fields.map((f) => {
      const copy = { ...f };
      delete copy.device_key;
      return copy;
    });
    localStorage.setItem(
      CACHE_KEY,
      JSON.stringify({
        ...data,
        fields: sanitizedFields,
      })
    );
  } catch {
    // localStorage full or not available — ignore silently
  }
}

/** Load previously saved dashboard data, or null if nothing is stored. */
export function loadDashboardCache(): DashboardCache | null {
  try {
    const raw = localStorage.getItem(CACHE_KEY);
    if (!raw) return null;
    return JSON.parse(raw) as DashboardCache;
  } catch {
    // Parse error or storage not available
    return null;
  }
}

/** Remove cached alertsData from DashboardCache so stale alerts are not shown after limit changes. */
export function clearCachedAlerts(): void {
  const existing = loadDashboardCache();
  if (!existing || existing.alertsData === undefined) return;
  saveDashboardCache({
    ...existing,
    alertsData: undefined,
  });
}

const PLAN_CACHE_KEY = "riego_plan_v1";

export interface PlanCache {
  savedAt: string; // ISO timestamp
  slots: import("./types").PlanSlot[];
}

/** Save plan slots into localStorage for offline resilience. */
export function savePlanCache(slots: import("./types").PlanSlot[]): void {
  try {
    localStorage.setItem(
      PLAN_CACHE_KEY,
      JSON.stringify({
        savedAt: new Date().toISOString(),
        slots,
      })
    );
  } catch {
    // localStorage full or not available — ignore silently
  }
}

/** Load previously saved plan from localStorage, or null if nothing is stored. */
export function loadPlanCache(): PlanCache | null {
  try {
    const raw = localStorage.getItem(PLAN_CACHE_KEY);
    if (!raw) return null;
    return JSON.parse(raw) as PlanCache;
  } catch {
    return null;
  }
}

// ─────────────────────────────────────────────────────────────────────────────
// Full cache wipe — call on logout or on login to avoid cross-farmer bleed.
// ─────────────────────────────────────────────────────────────────────────────

/** Remove all farmer-specific cached data from localStorage and memory. */
export function clearAllFarmerCaches(): void {
  try {
    localStorage.removeItem(CACHE_KEY);
    localStorage.removeItem(PLAN_CACHE_KEY);
    localStorage.removeItem("riego_session_done_v1");
  } catch {
    // quota or unavailable — ignore silently
  }
  clearSpeechCache();
  explanationMemoryCache.clear();
  fieldLogsMemoryCache.clear();
  sensorHistoryMemoryCache.clear();
}
