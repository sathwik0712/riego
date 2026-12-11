// lib/alertText.ts
// Builds localized alert message and action strings from backend alert_type + params.
// Falls back to the original English alert.message / alert.action when params are
// missing (e.g. older alerts with params = null) or unexpected.

import { formatNumber, formatTime } from "./format";
import { BackendAlert } from "./types";

export type AlertTextTranslator = (
  key: string,
  values?: Record<string, string | number>
) => string;

function isFiniteNumber(val: unknown): val is number {
  return typeof val === "number" && Number.isFinite(val);
}

function isPlainObject(val: unknown): val is Record<string, unknown> {
  return typeof val === "object" && val !== null && !Array.isArray(val);
}

function formatSessionTime(timeStr: unknown, locale: string): string | null {
  if (typeof timeStr !== "string") return null;
  const match = /^([01]\d|2[0-3]):([0-5]\d)$/.exec(timeStr);
  if (!match) return null;

  const hours = Number(match[1]);
  const minutes = Number(match[2]);
  const utcDate = new Date(Date.UTC(2026, 0, 1, hours, minutes, 0));
  return formatTime(utcDate, locale, { timeZone: "UTC" });
}

export function getAlertMessage(
  alert: BackendAlert,
  t: AlertTextTranslator,
  locale: string
): string {
  const params = alert.params;
  if (!isPlainObject(params)) {
    return alert.message;
  }

  const fieldName =
    typeof alert.field_name === "string" && alert.field_name.trim().length > 0
      ? alert.field_name.trim()
      : t("sessionDue.yourField");

  switch (alert.alert_type) {
    case "very_dry": {
      if (isFiniteNumber(params.moisture) && isFiniteNumber(params.dry_limit)) {
        return t("veryDry.message", {
          moisture: params.moisture,
          dry_limit: params.dry_limit,
        });
      }
      return alert.message;
    }

    case "sensor_offline": {
      if (Object.keys(params).length === 0) {
        return t("sensorOffline.neverMessage");
      }
      if (isFiniteNumber(params.age_value)) {
        if (params.age_unit === "hour") {
          return t("sensorOffline.staleHours", { count: params.age_value });
        }
        if (params.age_unit === "day") {
          return t("sensorOffline.staleDays", { count: params.age_value });
        }
      }
      return alert.message;
    }

    case "heavy_rain": {
      if (!isFiniteNumber(params.rain_mm)) {
        return alert.message;
      }
      if (params.day === "today") {
        return t("heavyRain.messageToday", { rain_mm: params.rain_mm });
      }
      if (params.day === "tomorrow") {
        return t("heavyRain.messageTomorrow", { rain_mm: params.rain_mm });
      }
      if (params.day === null) {
        return t("heavyRain.messageSoon", { rain_mm: params.rain_mm });
      }
      return alert.message;
    }

    case "session_due": {
      if (params.field_name === null || typeof params.field_name === "string") {
        const sessionFieldName =
          typeof params.field_name === "string" && params.field_name.length > 0
            ? params.field_name
            : t("sessionDue.yourField");
        return t("sessionDue.message", { fieldName: sessionFieldName });
      }
      return alert.message;
    }

    case "over_watering": {
      if (
        params.reason === "wet" &&
        isFiniteNumber(params.moisture) &&
        isFiniteNumber(params.upper_limit)
      ) {
        return t("overWatering.messageWet", {
          fieldName,
          moisture: formatNumber(params.moisture, locale),
          upper_limit: formatNumber(params.upper_limit, locale),
        });
      }
      if (
        params.reason === "too_much" &&
        isFiniteNumber(params.minutes_24h) &&
        isFiniteNumber(params.sessions_24h)
      ) {
        return t("overWatering.messageTooMuch", {
          fieldName,
          minutes_24h: formatNumber(params.minutes_24h, locale),
          sessions_24h: formatNumber(params.sessions_24h, locale),
        });
      }
      return alert.message;
    }

    case "drought_risk": {
      if (isFiniteNumber(params.moisture) && isFiniteNumber(params.dry_limit)) {
        return t("droughtRisk.message", {
          fieldName,
          moisture: formatNumber(params.moisture, locale),
          dry_limit: formatNumber(params.dry_limit, locale),
        });
      }
      return alert.message;
    }

    default:
      return alert.message;
  }
}

export function getAlertAction(
  alert: BackendAlert,
  t: AlertTextTranslator,
  locale: string
): string {
  const params = alert.params;
  if (!isPlainObject(params)) {
    return alert.action;
  }

  switch (alert.alert_type) {
    case "very_dry": {
      if (isFiniteNumber(params.moisture) && isFiniteNumber(params.dry_limit)) {
        return t("veryDry.action");
      }
      return alert.action;
    }

    case "sensor_offline": {
      if (Object.keys(params).length === 0) {
        return t("sensorOffline.action");
      }
      if (
        isFiniteNumber(params.age_value) &&
        (params.age_unit === "hour" || params.age_unit === "day")
      ) {
        return t("sensorOffline.action");
      }
      return alert.action;
    }

    case "heavy_rain": {
      if (
        isFiniteNumber(params.rain_mm) &&
        (params.day === "today" || params.day === "tomorrow" || params.day === null)
      ) {
        return t("heavyRain.action");
      }
      return alert.action;
    }

    case "session_due": {
      const formattedTime = formatSessionTime(params.time, locale);
      if (formattedTime !== null && isFiniteNumber(params.minutes)) {
        return t("sessionDue.action", {
          time: formattedTime,
          minutes: params.minutes,
        });
      }
      return alert.action;
    }

    case "over_watering": {
      if (
        (params.reason === "wet" &&
          isFiniteNumber(params.moisture) &&
          isFiniteNumber(params.upper_limit)) ||
        (params.reason === "too_much" &&
          isFiniteNumber(params.minutes_24h) &&
          isFiniteNumber(params.sessions_24h))
      ) {
        return t("overWatering.action");
      }
      return alert.action;
    }

    case "drought_risk": {
      if (isFiniteNumber(params.moisture) && isFiniteNumber(params.dry_limit)) {
        if (isFiniteNumber(params.duration_minutes) && params.duration_minutes > 0) {
          return t("droughtRisk.actionWithDuration", {
            duration_minutes: formatNumber(params.duration_minutes, locale),
          });
        }
        if (params.duration_minutes === null || params.duration_minutes === undefined) {
          return t("droughtRisk.actionNoDuration");
        }
      }
      return alert.action;
    }

    default:
      return alert.action;
  }
}
