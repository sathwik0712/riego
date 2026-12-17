// Data types for Riego
// Kept minimal and simple for Week 1 UI prototype

// Farmer profile info for the top bar
export interface FarmerProfile {
  name: string;
  initial: string;
}

// Today's single high-priority irrigation recommendation
export interface Advice {
  id: string;
  actionText: string; // e.g. "Water Field 1 at 6 AM for 30 minutes"
  fieldId: string;
  bestTime?: string;    // e.g. "6:00 - 6:30 AM"
  waterAmount?: string; // e.g. "1,200 L"
}


// One day of moisture readings for a field
export interface MoistureDataPoint {
  date: string;        // e.g. "Nov 9"
  moisture: number;    // 0–100 %
}

// 7-day history for a single field
export interface MoistureHistory {
  fieldId: string;
  data: MoistureDataPoint[];
}

// Target moisture band shown as a reference range on charts
export interface MoistureTarget {
  min: number;
  max: number;
}

// One upcoming irrigation event in today's schedule
export interface ScheduleItem {
  id: string;
  fieldId?: number | string; // Optional link to a registered field id
  time: string;            // e.g. "6:00 AM"
  fieldName: string;
  durationMinutes: number;
  done: boolean;
  doneAt?: string;         // e.g. "6:30 AM" or formatted completion timestamp
}

// Alert severity levels
export type AlertSeverity = "critical" | "warning" | "info" | string;

// Alert types produced by the backend alert engine
export type AlertType =
  | "very_dry"
  | "sensor_offline"
  | "heavy_rain"
  | "session_due"
  | "over_watering"
  | "drought_risk"
  | string;

// Alert lifecycle status
export type AlertStatus = "active" | "resolved" | string;

// Alert item returned by GET /alerts and POST /alerts/{id}/read
export interface BackendAlert {
  id: number;
  field_id: number;
  field_name: string;
  alert_type: AlertType;
  severity: AlertSeverity;
  message: string;
  action: string;
  params?: Record<string, string | number | null> | null;
  status: AlertStatus;
  created_at: string;
  resolved_at?: string | null;
  is_read: boolean;
}

// Response shape from GET /alerts
export interface AlertsResponse {
  alerts: BackendAlert[];
  active_count: number;
  unread_count: number;
}

// Response shape from POST /alerts/read-all
export interface AlertReadAllResponse {
  updated: number;
}

// Dashboard summary numbers shown as stat tiles
export interface SummaryStats {
  averageMoisture: number;  // % average across all fields
  rainChance: number;       // % probability of rain today
  activeAlerts: number;     // count of current alerts
  sensorsOnline: number;
  sensorsTotal: number;
  // Optional breakdowns for rich desktop tiles
  criticalAlerts?: number;
  warningAlerts?: number;
  infoAlerts?: number;
  lowestMoistureField?: { name: string; moisture: number };
}

// Current weather snapshot
export interface Weather {
  temperature: number; // in Celsius, e.g. 32
  rainExpected: boolean; // true = Yes, false = No
  humidity: number; // percentage, e.g. 60
}

// Soil moisture condition category
export type MoistureStatus = "good" | "okay" | "dry";

// Sensor operational status
export type SensorStatus = "online" | "stale";

// Registered farm field
export interface Field {
  id: string;
  name: string; // e.g. "Field 1"
  crop: string; // e.g. "Wheat"
  moisturePercentage: number; // 0 to 100
  status: MoistureStatus;
  // Desktop extra details (Step 3)
  sensorStatus?: SensorStatus;
  lastReadingMinutes?: number; // e.g. 5
  nextWateringTime?: string;   // e.g. "6:00 AM"
  sownDate?: string;           // e.g. "2026-10-14"
  area?: string;               // e.g. "2.5 acres"
  growthStage?: string;        // e.g. "Vegetative, day 32"
  history?: MoistureDataPoint[];
}

// Option item with icon and descriptive hint
export interface FormOption {
  id: string;
  label: string;
  icon: string;
  hint?: string;
  labelKey?: string;
  hintKey?: string;
}

// Field registration form state across the 5 steps (SRS Section 4.4)
export interface FieldFormData {
  // Auto-filled fields
  id: string; // Auto-generated ID, e.g. "fld-104"
  farmerId: string; // Fixed farmer ID, e.g. "farmer-1"
  registrationDate: string; // e.g. "2026-11-10"
  growthStage?: string; // Auto-calculated e.g. "Vegetative"

  // Screen 1: Field basics
  nickname: string; // Optional nickname, e.g. "North field"
  location: string; // Required place name or description, e.g. "Near Hyderabad, Telangana"
  latitude?: number | null; // Real latitude
  longitude?: number | null; // Real longitude
  areaSize: number | ""; // Required number, e.g. 2.5
  areaUnit: "acres" | "guntas"; // Required unit

  // Screen 2: Crop
  cropName: string; // Required, e.g. "Wheat"
  sowingDate: string; // Required, e.g. "2026-10-15"
  notSownYet: boolean; // Flag if "Not sown yet" is selected

  // Screen 3: Soil and water
  soilType: string; // Required: "Sandy" | "Loamy" | "Clay"
  waterSource: string; // Required: "Borewell" | "Canal" | "Tank" | "Rain-fed only"
  irrigationMethod: string; // Required: "Drip" | "Sprinkler" | "Flood"
  pumpFlowRate: number | ""; // Optional flow rate (L/h)
  pumpFlowRateUnknown: boolean; // Flag if farmer clicked "I don't know"
  pump_hp?: number | null; // Optional pump horsepower
  pumpHp?: number | ""; // Optional pump horsepower in form state
  pumpHpUnknown?: boolean; // Flag if farmer clicked "I don't know" for HP

  // Screen 4: Sensor device
  hasSensor: boolean | null; // Required choice: true (Yes) or false (Not yet)
  deviceId: string; // Required if hasSensor is true
}

// Language choice option for farmer authentication and preferences
export interface LanguageOption {
  code: string; // "en" | "hi" | "kn"
  label: string; // "English" | "हिन्दी" | "ಕನ್ನಡ"
}

// Signup form state for Task 2 Step 5
export interface SignupFormData {
  name: string;
  phone: string;
  village: string;
  preferredLanguage: string; // "en" | "hi" | "kn"
  email?: string;
}

export interface FarmerOut {
  farmer_id: string;
  name: string;
  phone: string;
  village: string;
  preferred_language: string;
  sms_enabled?: boolean;
  email?: string | null;
  email_saved?: boolean | null;
  created_at: string;
  token?: string | null;
}

export interface FarmerEmailResponse {
  email: string | null;
}

export interface SmsSettingsResponse {
  enabled: boolean;
  phone_last4: string;
}

// -------------------------------------------------------------
// Real backend telemetry and field schemas (FastAPI)
// -------------------------------------------------------------

// One raw reading returned by GET /sensor-readings/{field_id}/history
export interface SensorReading {
  time: string;              // ISO timestamp
  moisture_percent: number | null;
  raw_value: number;
  device_id: string;
  source?: "sensor" | "manual" | string;
}

// Full response from GET /sensor-readings/{field_id}/history
export interface SensorHistoryResponse {
  field_id: number;
  hours: number;
  count: number;
  readings: SensorReading[];
}

// Response from POST /fields/{field_id}/manual-reading
export interface ManualReadingResponse {
  field_id: number;
  moisture_percent: number;
  time: string;
  source: "manual";
}

// Real field record returned by GET /fields and POST /fields
export interface BackendField {
  id: number;
  farmer_id: string;
  nickname?: string | null;
  latitude: number;
  longitude: number;
  area: number;
  area_unit: "acres" | "guntas" | string;
  crop: string;
  sowing_date?: string | null; // "YYYY-MM-DD"
  soil_type: string;
  water_source: string;
  irrigation_method: string;
  pump_flow_rate?: number | null;
  pump_hp?: number | null;
  pump_flow_source?: string | null;
  has_sensor: boolean;
  device_id?: string | null;
  device_key?: string | null;
  alert_dry_limit?: number | null;
  alert_offline_hours?: number | null;
  alert_rain_mm?: number | null;
  registered_at: string;
  growth_stage: string;
}

// Request payload for creating a new field via POST /fields
export interface FieldCreateData {
  nickname?: string | null;
  latitude: number;
  longitude: number;
  area: number;
  area_unit: "acres" | "guntas" | string;
  crop: string;
  sowing_date?: string | null;
  soil_type: string;
  water_source: string;
  irrigation_method: string;
  pump_flow_rate?: number | null;
  pump_hp?: number | null;
  has_sensor: boolean;
  device_id?: string | null;
}

// Aggregate field conditions from GET /fields/{field_id}/conditions
export interface FieldConditions {
  field_id: number;
  nickname?: string | null;
  crop: string;
  days_since_sowing?: number | null;
  dry_limit?: number | null;
  upper_limit?: number | null;
  soil_moisture: {
    status: "good" | "okay" | "dry" | "stale" | "no_data" | string;
    message: string;
    moisture_percent?: number | null;
    level?: "dry" | "okay" | "good" | null;
    measured_at?: string | null;
    device_id?: string | null;
    source?: "sensor" | "manual" | string;
  };
  weather: {
    available: boolean;
    current?: any;
    forecast?: any[];
    rain_expected_soon?: boolean | null;
    rain_total_mm_next_2_days?: number | null;
    message?: string | null;
  };
  notes: string[];
}

// Single irrigation log entry returned by POST /irrigation-log and GET /fields/{field_id}/irrigation-log
export interface IrrigationLogEntry {
  id: number;
  field_id: number;
  started_at: string;
  duration_minutes: number;
  water_liters?: number | null;
  source: string;
  event_source?: string | null;
  irrigated_at?: string | null;
  recommendation_id?: number | null;
  created_at: string;
}

// History response from GET /fields/{field_id}/irrigation-log
export interface IrrigationLogResponse {
  field_id: number;
  days: number;
  count: number;
  logs: IrrigationLogEntry[];
}

// -------------------------------------------------------------
// Real ML recommendations and planner schemas
// -------------------------------------------------------------

// Advice item for one field — used by the AdviceCard slider
export type AdviceItemKind = "water" | "done" | "needs_reading" | "ok";
export interface AdviceItem {
  fieldId: number;
  fieldName: string;
  kind: AdviceItemKind;
  sentence: string;
  /** Earliest upcoming slot start (ISO) — used for ordering, type "water" only */
  slotStart?: string;
  /** Number of additional slots beyond the first */
  moreCount?: number;
  /** Field needed for manual reading button */
  readingField?: {
    id: number;
    name?: string | null;
    nickname?: string | null;
    crop: string;
  };
}

// Time-slotted irrigation session returned by GET /plan/today
export interface PlanSlot {
  start: string;            // ISO timestamp in IST e.g. "2026-11-19T18:00:00+05:30"
  duration_minutes: number; // Scheduled duration in minutes (0 if skipped)
  reason: string;           // Farmer-friendly plain sentence explaining the slot
  field_id: number;
  field_nickname: string;
  recommendation_id?: number | null;
  recommendation_status?: "pending" | "done" | "skipped" | "expired" | null;
  done?: boolean;
  done_at?: string | null;
  is_rain_dry?: boolean;
}

// Recommendation snapshot from GET /fields/{field_id}/recommendation
export interface FieldRecommendation {
  status: "ok" | "stale_reading" | "not_enough_data" | "paused_after_irrigation" | "error" | string;
  field_id: number;
  field_nickname?: string | null;
  should_irrigate?: boolean;
  probability?: number;
  threshold?: number;
  duration_minutes?: number | null;
  latest_moisture_pct?: number | null;
  moisture_source?: string | null;
  reading_age_hours?: number;
  message?: string;
  notes?: string[];
  action?: "water" | "wait" | "check" | string;
  advice_text?: string;
  slots?: PlanSlot[];
}

// -------------------------------------------------------------
// Geocoding and Location schemas
// -------------------------------------------------------------

export interface PlaceResult {
  name: string;
  state: string;
  country: string;
  lat: number;
  lon: number;
}

export interface ReversePlaceResult {
  name: string;
  state: string;
  country: string;
}

export interface DeviceKeyResponse {
  field_id: number;
  device_id: string;
  device_key: string;
}

/** Response from GET /fields/{field_id}/explain */
export interface FieldExplanation {
  field_id: number;
  action: "water" | "wait" | "check";
  headline: string;
  reasons: string[];
  headline_translated?: string | null;
  reasons_translated?: string[] | null;
  language?: "en" | "hi" | "kn" | null;
}

/** Response from POST /fields/{field_id}/ask */
export interface FieldAnswer {
  field_id: number;
  answer: string;
  lines: string[];
  source: string;
  answer_translated?: string | null;
  lines_translated?: string[] | null;
  language?: "en" | "hi" | "kn" | null;
}

export interface AlertSettingsDefaults {
  dry_limit: number;
  offline_hours: number;
  rain_mm: number;
}

export interface AlertSettingsResponse {
  field_id: number;
  dry_limit: number | null;
  offline_hours: number | null;
  rain_mm: number | null;
  defaults: AlertSettingsDefaults;
}

export interface AlertSettingsUpdate {
  dry_limit?: number | null;
  offline_hours?: number | null;
  rain_mm?: number | null;
}


