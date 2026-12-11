"use client";

// Alerts Page
// Displays real farmer alerts from GET /alerts with active alerts first and
// a "Recently resolved" section below. Supports offline cache fallback and
// explicit Mark as read / Mark all as read actions.

import { useCallback, useEffect, useState } from "react";
import { useLocale, useTranslations } from "next-intl";
import { getAlerts, markAlertRead, markAllAlertsRead } from "@/lib/api";
import { formatAlertTimeAgo } from "@/lib/alertHelpers";
import { getAlertAction, getAlertMessage } from "@/lib/alertText";
import { loadDashboardCache, saveDashboardCache } from "@/lib/cache";
import { SpeechLanguage } from "@/lib/useSpeech";
import { AlertSeverity, AlertType, BackendAlert } from "@/lib/types";
import LoadingCard from "@/components/LoadingCard";
import PushNotificationsCard from "@/components/PushNotificationsCard";
import SpeakerButton from "@/components/SpeakerButton";
import {
  AlertIcon,
  BellIcon,
  CheckIcon,
  ClockIcon,
  CloudRainIcon,
  DropIcon,
  DrySoilIcon,
  SensorOfflineIcon,
} from "@/components/icons";

const SEVERITY_STYLE: Record<
  AlertSeverity,
  {
    severityKey: "critical" | "warning" | "info";
    boxBg: string;
    boxBorder: string;
    iconColor: string;
    badgeBg: string;
    badgeBorder: string;
    badgeText: string;
    cardBorderUnread: string;
    cardBorderRead: string;
    actionBg: string;
    actionBorder: string;
    actionText: string;
  }
> = {
  critical: {
    severityKey: "critical",
    boxBg: "bg-[#FEE2E2]",
    boxBorder: "border-[#FCA5A5]",
    iconColor: "text-[#991B1B]",
    badgeBg: "bg-[#FEE2E2]",
    badgeBorder: "border-[#FCA5A5]",
    badgeText: "text-[#991B1B]",
    cardBorderUnread: "border-2 border-[#DC2626]",
    cardBorderRead: "border border-[#FCA5A5]",
    actionBg: "bg-[#FEF2F2]",
    actionBorder: "border-[#FCA5A5]/60",
    actionText: "text-[#7F1D1D]",
  },
  warning: {
    severityKey: "warning",
    boxBg: "bg-[#FEF3C7]",
    boxBorder: "border-[#FCD34D]",
    iconColor: "text-[#92400E]",
    badgeBg: "bg-[#FEF3C7]",
    badgeBorder: "border-[#FCD34D]",
    badgeText: "text-[#92400E]",
    cardBorderUnread: "border-2 border-[#D97706]",
    cardBorderRead: "border border-[#FCD34D]",
    actionBg: "bg-[#FFFBEB]",
    actionBorder: "border-[#FCD34D]/60",
    actionText: "text-[#78350F]",
  },
  info: {
    severityKey: "info",
    boxBg: "bg-[#EFF6FF]",
    boxBorder: "border-[#BAE6FD]",
    iconColor: "text-[#0369A1]",
    badgeBg: "bg-[#EFF6FF]",
    badgeBorder: "border-[#BAE6FD]",
    badgeText: "text-[#0369A1]",
    cardBorderUnread: "border-2 border-[#0284C7]",
    cardBorderRead: "border border-[#BAE6FD]",
    actionBg: "bg-[#F0F9FF]",
    actionBorder: "border-[#BAE6FD]/60",
    actionText: "text-[#0C4A6E]",
  },
};

function getAlertTypeIcon(alertType: AlertType, className: string) {
  if (alertType === "very_dry") return <DrySoilIcon className={className} />;
  if (alertType === "sensor_offline") return <SensorOfflineIcon className={className} />;
  if (alertType === "heavy_rain") return <CloudRainIcon className={className} />;
  if (alertType === "session_due") return <ClockIcon className={className} />;
  if (alertType === "over_watering") return <DropIcon className={className} />;
  if (alertType === "drought_risk") return <AlertIcon className={className} />;
  return <BellIcon className={className} />;
}

function getSeverityStyle(severity: AlertSeverity) {
  if (Object.prototype.hasOwnProperty.call(SEVERITY_STYLE, severity)) {
    return SEVERITY_STYLE[severity];
  }
  return SEVERITY_STYLE.info;
}

function getSeverityIcon(severity: AlertSeverity) {
  if (severity === "critical" || severity === "warning") {
    return <AlertIcon className="w-3.5 h-3.5 shrink-0" />;
  }
  return <BellIcon className="w-3.5 h-3.5 shrink-0" />;
}

export default function AlertsPage() {
  const locale = useLocale();
  const speechLang: SpeechLanguage = locale === "hi" || locale === "kn" ? locale : "en";
  const tAlerts = useTranslations("alerts");
  const tAlertText = useTranslations("alerts.text");
  const tTimeAgo = useTranslations("alerts.timeAgo");
  const [alerts, setAlerts] = useState<BackendAlert[]>([]);
  const [activeCount, setActiveCount] = useState(0);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [usingCache, setUsingCache] = useState(false);

  const [markingId, setMarkingId] = useState<number | null>(null);
  const [markingAll, setMarkingAll] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);

  const fetchAlerts = useCallback(async () => {
    setLoading(true);
    setError(null);
    setActionError(null);
    setUsingCache(false);

    try {
      const res = await getAlerts();
      setAlerts(res.alerts);
      setActiveCount(res.active_count);
      setUnreadCount(res.unread_count);

      const existing = loadDashboardCache();
      saveDashboardCache({
        savedAt: existing?.savedAt || new Date().toISOString(),
        fields: existing?.fields || [],
        conditionsByFieldId: existing?.conditionsByFieldId || {},
        alertsData: res,
      });
    } catch {
      const cached = loadDashboardCache()?.alertsData;
      if (cached) {
        setAlerts(cached.alerts);
        setActiveCount(cached.active_count);
        setUnreadCount(cached.unread_count);
        setUsingCache(true);
      } else {
        setError(tAlerts("loadError"));
      }
    } finally {
      setLoading(false);
    }
  }, [tAlerts]);

  useEffect(() => {
    let cancelled = false;
    getAlerts()
      .then((res) => {
        if (cancelled) return;
        setAlerts(res.alerts);
        setActiveCount(res.active_count);
        setUnreadCount(res.unread_count);
        const existing = loadDashboardCache();
        saveDashboardCache({
          savedAt: existing?.savedAt || new Date().toISOString(),
          fields: existing?.fields || [],
          conditionsByFieldId: existing?.conditionsByFieldId || {},
          alertsData: res,
        });
      })
      .catch(() => {
        if (cancelled) return;
        const cached = loadDashboardCache()?.alertsData;
        if (cached) {
          setAlerts(cached.alerts);
          setActiveCount(cached.active_count);
          setUnreadCount(cached.unread_count);
          setUsingCache(true);
        } else {
          setError(tAlerts("loadError"));
        }
      })
      .finally(() => {
        if (!cancelled) setLoading(false);
      });

    return () => {
      cancelled = true;
    };
  }, [tAlerts]);

  const handleMarkRead = async (alertId: number) => {
    const prevAlerts = alerts;
    const prevUnread = unreadCount;
    setActionError(null);
    setMarkingId(alertId);

    // Optimistic update
    const updatedAlerts = alerts.map((a) =>
      a.id === alertId ? { ...a, is_read: true } : a
    );
    setAlerts(updatedAlerts);
    setUnreadCount(Math.max(0, unreadCount - 1));

    try {
      await markAlertRead(alertId);
      const existing = loadDashboardCache();
      if (existing) {
        saveDashboardCache({
          ...existing,
          alertsData: {
            alerts: updatedAlerts,
            active_count: activeCount,
            unread_count: Math.max(0, prevUnread - 1),
          },
        });
      }
    } catch {
      // Revert on failure
      setAlerts(prevAlerts);
      setUnreadCount(prevUnread);
      setActionError(tAlerts("markReadError"));
    } finally {
      setMarkingId(null);
    }
  };

  const handleMarkAllRead = async () => {
    const prevAlerts = alerts;
    const prevUnread = unreadCount;
    setActionError(null);
    setMarkingAll(true);

    const updatedAlerts = alerts.map((a) => ({ ...a, is_read: true }));
    setAlerts(updatedAlerts);
    setUnreadCount(0);

    try {
      await markAllAlertsRead();
      const existing = loadDashboardCache();
      if (existing) {
        saveDashboardCache({
          ...existing,
          alertsData: {
            alerts: updatedAlerts,
            active_count: activeCount,
            unread_count: 0,
          },
        });
      }
    } catch {
      setAlerts(prevAlerts);
      setUnreadCount(prevUnread);
      setActionError(tAlerts("markAllReadError"));
    } finally {
      setMarkingAll(false);
    }
  };

  if (loading) {
    return (
      <div className="flex flex-col gap-6">
        <LoadingCard />
      </div>
    );
  }

  if (error) {
    return (
      <div className="bg-white rounded-3xl p-6 border border-[#FCA5A5] shadow-sm flex flex-col items-start gap-4">
        <div className="flex items-center gap-3 text-[#991B1B]">
          <AlertIcon className="w-6 h-6 shrink-0" />
          <p className="text-base font-semibold">{error}</p>
        </div>
        <button
          type="button"
          onClick={fetchAlerts}
          className="min-h-[56px] px-6 py-3 rounded-2xl bg-[#235334] text-[#FAF7EE] font-bold text-base hover:bg-[#1A3E27] active:scale-95 transition-all cursor-pointer"
        >
          {tAlerts("tryAgain")}
        </button>
      </div>
    );
  }

  const activeAlerts = alerts.filter((a) => a.status === "active");
  const resolvedAlerts = alerts.filter((a) => a.status !== "active");

  const renderAlertCard = (alert: BackendAlert, isResolved: boolean) => {
    const style = getSeverityStyle(alert.severity);
    const isUnread = !alert.is_read;
    const isBusy = markingId === alert.id;
    const alertMessage = getAlertMessage(alert, tAlertText, locale);
    const alertAction = getAlertAction(alert, tAlertText, locale);
    const speechText = [alertMessage, alertAction].filter(Boolean).join("\n");

    return (
      <article
        key={alert.id}
        className={`bg-white rounded-3xl p-6 shadow-sm flex flex-col justify-between gap-4 transition-all min-w-0 ${
          isResolved
            ? "border border-[#DCD6C0] opacity-70"
            : isUnread
              ? style.cardBorderUnread
              : style.cardBorderRead
        }`}
      >
        <div className="flex flex-col gap-3 min-w-0">
          {/* Top row: 48px type icon, field name + time, severity pill + New badge */}
          <div className="flex items-start justify-between gap-3 flex-wrap">
            <div className="flex items-center gap-3 min-w-0">
              <div
                className={`w-12 h-12 rounded-2xl ${style.boxBg} border ${style.boxBorder} flex items-center justify-center shrink-0`}
              >
                {getAlertTypeIcon(alert.alert_type, `w-6 h-6 ${style.iconColor}`)}
              </div>
              <div className="min-w-0">
                <p className="text-base font-bold text-[#1B2D21] truncate">
                  {alert.field_name}
                </p>
                <p className="text-sm text-[#5F6E62]">
                  {formatAlertTimeAgo(alert.created_at, tTimeAgo)}
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2 flex-wrap">
              {isUnread && (
                <span className="text-xs font-bold uppercase tracking-wide bg-[#235334] text-[#FAF7EE] px-2.5 py-1 rounded-full">
                  {tAlerts("newBadge")}
                </span>
              )}
              <span
                className={`inline-flex items-center gap-1.5 px-3 py-1 rounded-full border ${style.badgeBg} ${style.badgeBorder} ${style.badgeText} text-sm font-semibold`}
              >
                {getSeverityIcon(alert.severity)}
                <span>{tAlerts(`severity.${style.severityKey}`)}</span>
              </span>
            </div>
          </div>

          {/* Message + Speaker button */}
          <div className="flex items-start justify-between gap-3 min-w-0">
            <p className="flex-1 min-w-0 text-base font-semibold text-[#1B2D21] leading-relaxed break-words">
              {alertMessage}
            </p>
            <SpeakerButton
              text={speechText}
              language={speechLang}
              stopSignal={alert.is_read}
            />
          </div>

          {/* Action */}
          <div
            className={`p-4 rounded-2xl border ${style.actionBg} ${style.actionBorder}`}
          >
            <p className={`text-sm font-semibold leading-snug break-words ${style.actionText}`}>
              {alertAction}
            </p>
          </div>
        </div>

        {/* Mark as read button (>= 56px) */}
        {isUnread && (
          <button
            type="button"
            disabled={isBusy}
            onClick={() => handleMarkRead(alert.id)}
            className="w-full min-h-[56px] px-4 py-3 rounded-2xl bg-[#FAF7EE] hover:bg-[#EFEAD8] active:scale-95 text-[#235334] font-bold text-base border border-[#D1CAAD] transition-all disabled:opacity-60 cursor-pointer flex items-center justify-center gap-2"
          >
            <CheckIcon className="w-5 h-5 shrink-0" />
            <span>{isBusy ? tAlerts("markingRead") : tAlerts("markAsRead")}</span>
          </button>
        )}
      </article>
    );
  };

  return (
    <div className="flex flex-col gap-6 min-w-0">
      {/* Header Card */}
      <section
        aria-label={tAlerts("title")}
        className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4"
      >
        <div className="flex items-start gap-4 min-w-0">
          <div className="w-12 h-12 rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] flex items-center justify-center text-[#235334] shrink-0">
            <BellIcon className="w-6 h-6" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2.5 flex-wrap">
              <h1 className="text-xl sm:text-2xl font-bold text-[#1B2D21]">
                {tAlerts("title")}
              </h1>
              {activeCount > 0 && (
                <span className="text-sm font-semibold bg-[#FEF3C7] text-[#92400E] px-3 py-0.5 rounded-full border border-[#FCD34D]">
                  {activeCount} {tAlerts("activeCountSuffix")}
                </span>
              )}
              {unreadCount > 0 && (
                <span className="text-sm font-semibold bg-[#235334] text-[#FAF7EE] px-3 py-0.5 rounded-full">
                  {unreadCount} {tAlerts("unreadCountSuffix")}
                </span>
              )}
            </div>
            <p className="text-sm text-[#5F6E62] mt-1">
              {tAlerts("subtitle")}
            </p>
          </div>
        </div>

        {unreadCount > 0 && (
          <button
            type="button"
            disabled={markingAll}
            onClick={handleMarkAllRead}
            className="min-h-[56px] px-5 py-3 rounded-2xl bg-[#235334] hover:bg-[#1A3E27] active:scale-95 text-[#FAF7EE] font-bold text-base transition-all disabled:opacity-60 cursor-pointer shrink-0"
          >
            {markingAll ? tAlerts("markingAllRead") : tAlerts("markAllAsRead")}
          </button>
        )}
      </section>

      {/* Phone notifications card */}
      <PushNotificationsCard />

      {/* Offline cached notice */}
      {usingCache && (
        <div className="bg-[#FAF7EE] border border-[#D1CAAD] rounded-2xl px-4 py-3 text-sm font-semibold text-[#5F6E62] flex items-center justify-between gap-3 flex-wrap">
          <span>{tAlerts("showingSaved")}</span>
          <button
            type="button"
            onClick={fetchAlerts}
            className="min-h-[40px] px-3 py-1.5 rounded-xl bg-[#235334] text-[#FAF7EE] font-semibold text-sm hover:bg-[#1A3E27] cursor-pointer"
          >
            {tAlerts("tryAgain")}
          </button>
        </div>
      )}

      {/* Action error banner */}
      {actionError && (
        <div
          role="alert"
          className="bg-[#FEE2E2] border border-[#FCA5A5] text-[#991B1B] rounded-2xl p-4 text-sm font-semibold flex items-center gap-2.5"
        >
          <AlertIcon className="w-5 h-5 shrink-0" />
          <span>{actionError}</span>
        </div>
      )}

      {/* Empty state */}
      {alerts.length === 0 ? (
        <div className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm text-center flex flex-col items-center justify-center min-h-[200px] gap-3">
          <div className="w-12 h-12 rounded-2xl bg-[#EAF5EB] border border-[#A3D9A5] flex items-center justify-center text-[#235334]">
            <CheckIcon className="w-6 h-6" />
          </div>
          <p className="text-base font-semibold text-[#1B2D21]">
            {tAlerts("empty")}
          </p>
        </div>
      ) : (
        <>
          {/* Active alerts */}
          {activeAlerts.length > 0 && (
            <section aria-label={tAlerts("title")} className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-stretch">
              {activeAlerts.map((alert) => renderAlertCard(alert, false))}
            </section>
          )}

          {/* Recently resolved alerts */}
          {resolvedAlerts.length > 0 && (
            <section aria-label={tAlerts("recentlyResolved")} className="flex flex-col gap-3">
              <h2 className="text-lg font-bold text-[#5F6E62] px-1">
                {tAlerts("recentlyResolved")}
              </h2>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 items-stretch">
                {resolvedAlerts.map((alert) => renderAlertCard(alert, true))}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  );
}
