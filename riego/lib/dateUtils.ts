// Utility functions for formatting dates and times in Asia/Kolkata (IST)

import { formatDate, formatTime } from "./format";

const IST_TIMEZONE = "Asia/Kolkata";

/**
 * Format an ISO timestamp string into 12-hour IST time style (e.g. "6 PM", "6:30 PM", "6 AM").
 * Always uses Asia/Kolkata timezone, never the device's local timezone.
 */
export function formatTimeIST(isoStr: string, locale = "en"): string {
  return formatTime(isoStr, locale, {
    timeZone: IST_TIMEZONE,
    omitZeroMinutes: true,
  });
}

/**
 * Categorize a slot timestamp into "today", "tomorrow", or "other" in IST.
 */
export function getSlotDayGroup(isoStr: string): "today" | "tomorrow" | "other" {
  try {
    const slotDate = new Date(isoStr);
    if (isNaN(slotDate.getTime())) return "today";

    const dateFormatter = new Intl.DateTimeFormat("en-CA", {
      timeZone: IST_TIMEZONE,
      year: "numeric",
      month: "2-digit",
      day: "2-digit",
    });

    const now = new Date();
    const todayStr = dateFormatter.format(now);

    const tomorrow = new Date(now.getTime() + 24 * 60 * 60 * 1000);
    const tomorrowStr = dateFormatter.format(tomorrow);

    const slotDateStr = dateFormatter.format(slotDate);

    if (slotDateStr === todayStr) return "today";
    if (slotDateStr === tomorrowStr) return "tomorrow";
    return "other";
  } catch {
    return "today";
  }
}

/**
 * Format a saved timestamp into a friendly "Last updated" line (e.g. "19 Nov, 6:00 PM").
 */
export function formatLastUpdatedIST(isoStr: string, locale = "en"): string {
  return formatDate(isoStr, locale, "lastUpdated");
}
