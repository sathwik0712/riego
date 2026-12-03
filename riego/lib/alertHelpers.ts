// Shared formatting helpers for alerts UI

import { STRINGS } from "./strings";

/** Format an ISO timestamp into plain relative time like "2 hours ago". */
export function formatAlertTimeAgo(isoDate: string): string {
  const ts = new Date(isoDate).getTime();
  if (Number.isNaN(ts)) return "";

  const diffMs = Math.max(0, Date.now() - ts);
  const diffMinutes = Math.floor(diffMs / 60000);
  const t = STRINGS.alerts.timeAgo;

  if (diffMinutes < 1) return t.justNow;
  if (diffMinutes === 1) return t.minuteOne;
  if (diffMinutes < 60) return `${diffMinutes} ${t.minutesSuffix}`;

  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours === 1) return t.hourOne;
  if (diffHours < 48) return `${diffHours} ${t.hoursSuffix}`;

  const diffDays = Math.floor(diffHours / 24);
  if (diffDays === 1) return t.dayOne;
  return `${diffDays} ${t.daysSuffix}`;
}
