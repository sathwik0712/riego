// Shared formatting helpers for alerts UI

/** Format an ISO timestamp into plain relative time like "2 hours ago". */
export function formatAlertTimeAgo(
  isoDate: string,
  tTimeAgo: (key: string) => string
): string {
  const ts = new Date(isoDate).getTime();
  if (Number.isNaN(ts)) return "";

  const diffMs = Math.max(0, Date.now() - ts);
  const diffMinutes = Math.floor(diffMs / 60000);

  if (diffMinutes < 1) return tTimeAgo("justNow");
  if (diffMinutes === 1) return tTimeAgo("minuteOne");
  if (diffMinutes < 60) return `${diffMinutes} ${tTimeAgo("minutesSuffix")}`;

  const diffHours = Math.floor(diffMinutes / 60);
  if (diffHours === 1) return tTimeAgo("hourOne");
  if (diffHours < 48) return `${diffHours} ${tTimeAgo("hoursSuffix")}`;

  const diffDays = Math.floor(diffHours / 24);
  if (diffDays === 1) return tTimeAgo("dayOne");
  return `${diffDays} ${tTimeAgo("daysSuffix")}`;
}
