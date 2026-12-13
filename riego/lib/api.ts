// API Connection Layer for Riego
// Communicates with the FastAPI backend and provides friendly farmer-facing error handling.
// Every call to a protected endpoint sends "Authorization: Bearer <token>".
// A 401 response clears the session and redirects to /login.

import { tClient } from "./clientMessages";
import { getLocaleFromCookie, SupportedLocale } from "./locale";
import {
  sampleAdvice,
  sampleFarmer,
  sampleFields,
  sampleSchedule,
} from "./sampleData";
import {
  Advice,
  AlertReadAllResponse,
  AlertsResponse,
  BackendAlert,
  BackendField,
  FarmerEmailResponse,
  FarmerProfile,
  FieldConditions,
  FieldCreateData,
  FieldRecommendation,
  IrrigationLogEntry,
  IrrigationLogResponse,
  ManualReadingResponse,
  PlanSlot,
  ScheduleItem,
  SensorHistoryResponse,
  SmsSettingsResponse,
  PlaceResult,
  ReversePlaceResult,
  DeviceKeyResponse,
  FieldExplanation,
  FieldAnswer,
  AlertSettingsResponse,
  AlertSettingsUpdate,
} from "./types";

export type {
  PlaceResult,
  ReversePlaceResult,
  DeviceKeyResponse,
  FieldExplanation,
  FieldAnswer,
  AlertSettingsResponse,
  AlertSettingsUpdate,
};

// Base API address from environment variable (falls back to local FastAPI backend)
const BASE_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");

// Custom error with HTTP status code and farmer-friendly message
export class ApiError extends Error {
  status: number;
  isTimeout: boolean;

  constructor(status: number, message: string, isTimeout = false) {
    super(message);
    this.name = "ApiError";
    this.status = status;
    this.isTimeout = isTimeout;
  }
}

export type SpeechErrorCode = "offline" | "limit" | "unavailable";

export class SpeechError extends Error {
  code: SpeechErrorCode;

  constructor(code: SpeechErrorCode) {
    super(code);
    this.name = "SpeechError";
    this.code = code;
  }
}

export type PushErrorCode = "not_configured" | "limit" | "network" | "other";

export class PushError extends Error {
  code: PushErrorCode;

  constructor(code: PushErrorCode) {
    super(code);
    this.name = "PushError";
    this.code = code;
  }
}

// Paths that do NOT need an Authorization header
const UNPROTECTED_PATHS = new Set([
  "/health",
  "/auth/request-otp",
  "/auth/verify-otp",
  "/auth/signup",
  "/push/public-key",
]);

function isProtected(path: string): boolean {
  const normalised = path.startsWith("/") ? path : `/${path}`;
  // sensor-readings POST is unprotected (hardware device ingest handled server-side)
  // but we don't call that from the frontend, so checking the set is enough here
  return !UNPROTECTED_PATHS.has(normalised);
}

/** Handle a 401: clear session + all cached data, then redirect to /login. */
function handle401(): never {
  // Import lazily to avoid circular deps at module load time
  const { clearSession } = require("./auth") as typeof import("./auth");
  const { clearAllFarmerCaches } = require("./cache") as typeof import("./cache");
  clearSession();
  clearAllFarmerCaches();
  if (typeof window !== "undefined") {
    const url = new URL("/login", window.location.href);
    url.searchParams.set("reason", "session_expired");
    window.location.href = url.toString();
  }
  // TypeScript needs a never return; throw to satisfy it
  throw new ApiError(401, tClient("apiErrors.pleaseLogInAgain"));
}

// Core request helper: sends JSON, aborts after timeoutMs (default 10s), parses responses
async function request<T>(path: string, options: RequestInit = {}, timeoutMs = 10000): Promise<T> {
  const normalizedPath = path.startsWith("/") ? path : `/${path}`;
  const url = `${BASE_URL}${normalizedPath}`;

  // Abort request if it takes longer than timeoutMs
  const controller = new AbortController();
  let timedOut = false;
  const timeoutId = setTimeout(() => {
    timedOut = true;
    controller.abort();
  }, timeoutMs);

  // Build headers — add bearer token for protected paths
  const extraHeaders: Record<string, string> = {};
  if (isProtected(normalizedPath) && typeof window !== "undefined") {
    const { getToken } = require("./auth") as typeof import("./auth");
    const token = getToken();
    if (token) {
      extraHeaders["Authorization"] = `Bearer ${token}`;
    }
  }

  try {
    const res = await fetch(url, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        Accept: "application/json",
        ...extraHeaders,
        ...(options.headers || {}),
      },
      signal: controller.signal,
    });

    // Parse JSON if the response contains it
    let data: any = null;
    const contentType = res.headers.get("content-type");
    if (contentType && contentType.includes("application/json")) {
      try {
        data = await res.json();
      } catch {
        data = null;
      }
    }

    // 401: session expired or invalid — clear and redirect
    if (res.status === 401) {
      handle401();
    }

    // Handle HTTP error responses
    if (!res.ok) {
      // Server error (500 and above)
      if (res.status >= 500) {
        throw new ApiError(res.status, tClient("apiErrors.generic"));
      }

      // Client error (400, 404, etc.): use server's message when available
      let message = "";
      if (data) {
        if (typeof data.detail === "string") {
          message = data.detail;
        } else if (Array.isArray(data.detail) && data.detail[0]?.msg) {
          message = data.detail.map((item: any) => item.msg).join(", ");
        } else if (typeof data.message === "string") {
          message = data.message;
        }
      }

      if (!message) {
        message = res.status === 404 ? tClient("apiErrors.notFound") : tClient("apiErrors.generic");
      }

      throw new ApiError(res.status, message);
    }

    return data as T;
  } catch (err: unknown) {
    if (err instanceof ApiError) {
      throw err;
    }

    // Network disconnection, DNS failure, or timeout
    throw new ApiError(0, tClient("apiErrors.network"), timedOut);
  } finally {
    clearTimeout(timeoutId);
  }
}

// Send a GET request to the backend
export async function apiGet<T>(path: string): Promise<T> {
  return request<T>(path, { method: "GET" });
}

// Send a POST request with JSON body to the backend
export async function apiPost<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
}

// Send a PATCH request with JSON body to the backend
export async function apiPatch<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: "PATCH",
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
}

// Send a PUT request with JSON body to the backend
export async function apiPut<T>(path: string, body?: unknown): Promise<T> {
  return request<T>(path, {
    method: "PUT",
    body: body !== undefined ? JSON.stringify(body) : undefined,
  });
}

// ----------------------------------------------------------------------------
// Auth API calls (unprotected)
// ----------------------------------------------------------------------------

export interface RequestOtpResponse {
  message: string;
  expires_in_seconds: number;
}

export interface VerifyOtpResponse {
  token: string;
  farmer: {
    farmer_id: string;
    name: string;
    phone: string;
    village: string;
    preferred_language: string;
    created_at: string;
  };
}

export interface SignupResponse {
  farmer_id: string;
  name: string;
  phone: string;
  village: string;
  preferred_language: string;
  sms_enabled?: boolean;
  email?: string | null;
  email_saved?: boolean | null;
  created_at: string;
  token: string;
}

/** POST /auth/request-otp */
export async function requestOtp(phone: string): Promise<RequestOtpResponse> {
  return apiPost<RequestOtpResponse>("/auth/request-otp", { phone });
}

/** POST /auth/verify-otp */
export async function verifyOtp(phone: string, otp: string): Promise<VerifyOtpResponse> {
  return apiPost<VerifyOtpResponse>("/auth/verify-otp", { phone, otp });
}

/** POST /auth/signup */
export async function signupFarmer(data: {
  name: string;
  phone: string;
  village: string;
  preferred_language: string;
  email?: string;
}): Promise<SignupResponse> {
  return apiPost<SignupResponse>("/auth/signup", data);
}

/** GET /farmer/email — returns the logged-in farmer's optional email address. */
export async function getFarmerEmail(): Promise<FarmerEmailResponse> {
  return apiGet<FarmerEmailResponse>("/farmer/email");
}

/** PUT /farmer/email — sets or clears (null) the logged-in farmer's email address. */
export async function saveFarmerEmail(
  email: string | null
): Promise<FarmerEmailResponse> {
  return apiPut<FarmerEmailResponse>("/farmer/email", { email });
}

/** GET /sms/settings — returns SMS alert opt-in status and masked phone last 4 digits. */
export async function getSmsSettings(): Promise<SmsSettingsResponse> {
  return apiGet<SmsSettingsResponse>("/sms/settings");
}

/** PUT /sms/settings — enables or disables SMS alerts for the logged-in farmer. */
export async function saveSmsSettings(
  enabled: boolean
): Promise<SmsSettingsResponse> {
  return apiPut<SmsSettingsResponse>("/sms/settings", { enabled });
}

/** GET /auth/me — returns the current farmer from their token. */
export async function getMe(): Promise<SignupResponse> {
  return apiGet<SignupResponse>("/auth/me");
}

/** POST /auth/logout — invalidates the token on the server. Ignores failures. */
export async function logoutFromServer(): Promise<void> {
  try {
    await apiPost<{ message: string }>("/auth/logout");
  } catch {
    // best-effort — always clear locally regardless
  }
}

// ----------------------------------------------------------------------------
// Prototype data access functions (kept for existing screens until connected)
// ----------------------------------------------------------------------------

export async function getFarmerProfile(): Promise<FarmerProfile> {
  return sampleFarmer;
}

export async function getAdvice(): Promise<Advice> {
  // Sample advice — connects to ML engine in a later step
  return sampleAdvice;
}

// Fetch all registered fields from the backend
export async function getFields(): Promise<BackendField[]> {
  try {
    return await apiGet<BackendField[]>("/fields");
  } catch (err) {
    // If backend is unreachable during server-side build prerendering, fall back gracefully
    if (typeof window === "undefined") {
      return sampleFields.map((f, i) => ({
        id: i + 1,
        farmer_id: "farmer_001",
        nickname: f.name,
        name: f.name,
        crop: f.crop,
        latitude: 13.0827,
        longitude: 77.5877,
        area: 2.5,
        area_unit: "acres",
        sowing_date: f.sownDate || null,
        soil_type: "Loamy",
        water_source: "Borewell",
        irrigation_method: "Drip",
        pump_flow_rate: null,
        has_sensor: true,
        device_id: null,
        registered_at: new Date().toISOString(),
        growth_stage: f.growthStage || "Vegetative",
        moisturePercentage: f.moisturePercentage,
        status: f.status,
      })) as any;
    }
    throw err;
  }
}

// Fetch a single field by ID
export async function getField(fieldId: number): Promise<BackendField> {
  return apiGet<BackendField>(`/fields/${fieldId}`);
}

// Record a manual soil moisture reading for a field
export async function addManualReading(
  fieldId: number,
  moisturePercent: number
): Promise<ManualReadingResponse> {
  const res = await apiPost<ManualReadingResponse>(`/fields/${fieldId}/manual-reading`, {
    moisture_percent: moisturePercent,
  });
  const { clearFieldExplanationCache } = await import("./cache");
  clearFieldExplanationCache(fieldId);
  return res;
}

// Register a new field on the backend
export async function createField(data: FieldCreateData): Promise<BackendField> {
  const payload: Record<string, any> = { ...data };

  // Only send pump_flow_rate if farmer gave one (> 0); never send 0 or empty string
  if (
    payload.pump_flow_rate === undefined ||
    payload.pump_flow_rate === null ||
    payload.pump_flow_rate === "" ||
    Number(payload.pump_flow_rate) <= 0 ||
    isNaN(Number(payload.pump_flow_rate))
  ) {
    delete payload.pump_flow_rate;
  } else {
    payload.pump_flow_rate = Number(payload.pump_flow_rate);
  }

  // Only send pump_hp if farmer gave one (> 0); never send 0 or empty string
  if (
    payload.pump_hp === undefined ||
    payload.pump_hp === null ||
    payload.pump_hp === "" ||
    Number(payload.pump_hp) <= 0 ||
    isNaN(Number(payload.pump_hp))
  ) {
    delete payload.pump_hp;
  } else {
    payload.pump_hp = Number(payload.pump_hp);
  }

  // Remove any client-side IDs — the backend reads farmer from token and assigns field id
  delete payload.farmer_id;
  delete payload.farmerId;
  delete payload.id;

  return apiPost<BackendField>("/fields", payload as FieldCreateData);
}

// Fetch telemetry and combined conditions for a single field
export async function getFieldConditions(fieldId: number): Promise<FieldConditions> {
  return apiGet<FieldConditions>(`/fields/${fieldId}/conditions`);
}

// Fetch sensor reading history for a field for the last N hours (default 168 = 7 days)
export async function getSensorHistory(fieldId: number, hours = 168): Promise<SensorHistoryResponse> {
  return apiGet<SensorHistoryResponse>(`/sensor-readings/${fieldId}/history?hours=${hours}`);
}

// Record an irrigation event for a field (started_at = now UTC, event_source = farmer_tap, irrigated_at = now UTC)
// If the backend returns 404 or 422 for the recommendation_id, retries once without it.
export async function logIrrigation(
  fieldId: number,
  durationMinutes: number,
  recommendationId?: number | null
): Promise<IrrigationLogEntry> {
  const nowIso = new Date().toISOString();
  const payload = {
    field_id: fieldId,
    duration_minutes: durationMinutes,
    started_at: nowIso,
    irrigated_at: nowIso,
    event_source: "farmer_tap",
    source: "farmer",
    recommendation_id: recommendationId ?? null,
  };

  try {
    const res = await apiPost<IrrigationLogEntry>("/irrigation-log", payload);
    const { clearFieldExplanationCache } = await import("./cache");
    clearFieldExplanationCache(fieldId);
    return res;
  } catch (err: any) {
    if (recommendationId && (err?.status === 404 || err?.status === 422)) {
      return await apiPost<IrrigationLogEntry>("/irrigation-log", {
        ...payload,
        recommendation_id: null,
      });
    }
    throw err;
  }
}

// Fetch irrigation logs for a field over the last N days (default 1 day)
export async function getIrrigationLog(
  fieldId: number,
  days = 1
): Promise<IrrigationLogResponse> {
  return apiGet<IrrigationLogResponse>(`/fields/${fieldId}/irrigation-log?days=${days}`);
}

// Fetch the farmer's time-slotted irrigation plan — backend infers farmer from token
export async function getTodayPlan(): Promise<PlanSlot[]> {
  return apiGet<PlanSlot[]>("/plan/today");
}

// Fetch ML recommendation and schedule for a single field
export async function getFieldRecommendation(fieldId: number): Promise<FieldRecommendation> {
  return apiGet<FieldRecommendation>(`/fields/${fieldId}/recommendation`);
}

export async function getTodaySchedule(): Promise<ScheduleItem[]> {
  // Sample schedule — connects to irrigation planner in a later step
  return sampleSchedule;
}

/** GET /alerts — active alerts and resolved alerts from the last 7 days. */
export async function getAlerts(): Promise<AlertsResponse> {
  return apiGet<AlertsResponse>("/alerts");
}

/** POST /alerts/{id}/read — mark a single alert as read. */
export async function markAlertRead(alertId: number): Promise<BackendAlert> {
  return apiPost<BackendAlert>(`/alerts/${alertId}/read`);
}

/** POST /alerts/read-all — mark all unread alerts as read. */
export async function markAllAlertsRead(): Promise<AlertReadAllResponse> {
  return apiPost<AlertReadAllResponse>("/alerts/read-all");
}

// ----------------------------------------------------------------------------
// Geocoding and Location APIs
// ----------------------------------------------------------------------------

/** Search places by name query (2 to 80 characters). Returns up to 5 places. */
export async function searchPlaces(q: string): Promise<PlaceResult[]> {
  const trimmed = q.trim();
  if (trimmed.length < 2) return [];
  return apiGet<PlaceResult[]>(`/geo/search?q=${encodeURIComponent(trimmed)}`);
}

/** Reverse geocode coordinates to place details (name, state, country). */
export async function reversePlace(lat: number, lon: number): Promise<ReversePlaceResult | null> {
  const res = await apiGet<ReversePlaceResult | ReversePlaceResult[]>(`/geo/reverse?lat=${lat}&lon=${lon}`);
  if (!res || (Array.isArray(res) && res.length === 0)) {
    return null;
  }
  return Array.isArray(res) ? res[0] : res;
}

/** Update the latitude and longitude of an existing field. */
export async function updateFieldLocation(
  fieldId: number,
  lat: number,
  lon: number
): Promise<BackendField> {
  return apiPatch<BackendField>(`/fields/${fieldId}/location`, {
    latitude: lat,
    longitude: lon,
  });
}

/** POST /fields/{field_id}/device-key — make or rotate device key (farmer token protected) */
export async function rotateDeviceKey(fieldId: number): Promise<DeviceKeyResponse> {
  return apiPost<DeviceKeyResponse>(`/fields/${fieldId}/device-key`);
}

/** GET /fields/{field_id}/explain — plain-language irrigation explanation. Never cached. */
export async function getFieldExplanation(
  fieldId: number,
  language?: SupportedLocale
): Promise<FieldExplanation> {
  const lang = language ?? getLocaleFromCookie();
  return apiGet<FieldExplanation>(
    `/fields/${fieldId}/explain?language=${encodeURIComponent(lang)}`
  );
}

/** POST /fields/{field_id}/ask — ask a question about irrigation advice. Never cached. */
export async function askFieldQuestion(
  fieldId: number,
  question: string,
  language?: SupportedLocale
): Promise<FieldAnswer> {
  const lang = language ?? getLocaleFromCookie();
  return apiPost<FieldAnswer>(`/fields/${fieldId}/ask`, {
    question,
    language: lang,
  });
}

interface BackendTTSResponse {
  audio_base64: string;
  mime_type: string;
  language: string;
  cached: boolean;
}

/** GET /fields/{field_id}/alert-settings — read per-field alert thresholds and defaults. */
export async function getAlertSettings(
  fieldId: number
): Promise<AlertSettingsResponse> {
  return apiGet<AlertSettingsResponse>(`/fields/${fieldId}/alert-settings`);
}

/** PUT /fields/{field_id}/alert-settings — save or reset per-field alert thresholds. */
export async function saveAlertSettings(
  fieldId: number,
  payload: AlertSettingsUpdate
): Promise<AlertSettingsResponse> {
  const res = await apiPut<AlertSettingsResponse>(
    `/fields/${fieldId}/alert-settings`,
    payload
  );
  const { clearFieldExplanationCache, clearCachedAlerts } = await import("./cache");
  clearFieldExplanationCache(fieldId);
  clearCachedAlerts();
  return res;
}

/** POST /tts — synthesize speech audio for advice text with a 20s timeout. */
export async function fetchSpeech(
  text: string,
  language: "en" | "hi" | "kn"
): Promise<{ audioBase64: string; mimeType: string }> {
  if (typeof navigator !== "undefined" && navigator.onLine === false) {
    throw new SpeechError("offline");
  }

  try {
    const res = await request<BackendTTSResponse>(
      "/tts",
      {
        method: "POST",
        body: JSON.stringify({ text, language }),
      },
      20000
    );

    if (
      !res ||
      typeof res.audio_base64 !== "string" ||
      !res.audio_base64 ||
      typeof res.mime_type !== "string" ||
      !res.mime_type
    ) {
      throw new SpeechError("unavailable");
    }

    return {
      audioBase64: res.audio_base64,
      mimeType: res.mime_type,
    };
  } catch (err: unknown) {
    if (err instanceof SpeechError) {
      throw err;
    }
    if (err instanceof ApiError) {
      if (err.isTimeout) {
        throw new SpeechError("unavailable");
      }
      if (err.status === 0) {
        throw new SpeechError("offline");
      }
      if (err.status === 429) {
        throw new SpeechError("limit");
      }
    }
    throw new SpeechError("unavailable");
  }
}

function toPushError(err: unknown): PushError {
  if (err instanceof PushError) return err;
  if (err instanceof ApiError) {
    if (err.status === 503) return new PushError("not_configured");
    if (err.status === 429) return new PushError("limit");
    if (err.status === 0) return new PushError("network");
  }
  return new PushError("other");
}

/** GET /push/public-key — fetch VAPID public key (no login required). */
export async function getPushPublicKey(): Promise<string> {
  try {
    const res = await apiGet<{ public_key: string }>("/push/public-key");
    if (!res || typeof res.public_key !== "string" || !res.public_key.trim()) {
      throw new PushError("not_configured");
    }
    return res.public_key.trim();
  } catch (err: unknown) {
    throw toPushError(err);
  }
}

/** POST /push/subscribe — save or update browser push subscription for the farmer. */
export async function subscribePush(
  subscription: PushSubscriptionJSON,
  language: SupportedLocale
): Promise<{ subscribed: boolean }> {
  try {
    return await apiPost<{ subscribed: boolean }>("/push/subscribe", {
      endpoint: subscription.endpoint,
      keys: subscription.keys,
      language,
    });
  } catch (err: unknown) {
    throw toPushError(err);
  }
}

/** POST /push/unsubscribe — remove browser push subscription for the farmer. */
export async function unsubscribePush(
  endpoint: string
): Promise<{ unsubscribed: boolean }> {
  try {
    return await apiPost<{ unsubscribed: boolean }>("/push/unsubscribe", {
      endpoint,
    });
  } catch (err: unknown) {
    throw toPushError(err);
  }
}

/** POST /push/test — send a test push notification to all farmer devices. */
export async function sendTestPush(): Promise<{ sent: number }> {
  try {
    return await apiPost<{ sent: number }>("/push/test");
  } catch (err: unknown) {
    throw toPushError(err);
  }
}

