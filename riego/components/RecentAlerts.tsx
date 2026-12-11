"use client";

// Recent alerts preview component for desktop Home page
// Displays up to 3 latest real alerts with inline SVG line icons, linking to /alerts.

import Link from "next/link";
import { useLocale, useTranslations } from "next-intl";
import { formatAlertTimeAgo } from "../lib/alertHelpers";
import { getAlertAction, getAlertMessage } from "../lib/alertText";
import { SpeechLanguage } from "../lib/useSpeech";
import { AlertSeverity, AlertType, BackendAlert } from "../lib/types";
import SpeakerButton from "./SpeakerButton";
import {
  AlertIcon,
  BellIcon,
  CheckIcon,
  ClockIcon,
  CloudRainIcon,
  DropIcon,
  DrySoilIcon,
  SensorOfflineIcon,
} from "./icons";

interface RecentAlertsProps {
  alerts: BackendAlert[];
}

const SEVERITY_CONFIG: Record<
  AlertSeverity,
  {
    boxBg: string;
    boxBorder: string;
    iconColor: string;
    badgeBg: string;
    badgeText: string;
    badgeBorder: string;
    severityKey: "critical" | "warning" | "info";
  }
> = {
  critical: {
    boxBg: "bg-[#FEE2E2]",
    boxBorder: "border-[#FCA5A5]",
    iconColor: "text-[#991B1B]",
    badgeBg: "bg-[#FEE2E2]",
    badgeText: "text-[#991B1B]",
    badgeBorder: "border-[#FCA5A5]",
    severityKey: "critical",
  },
  warning: {
    boxBg: "bg-[#FEF3C7]",
    boxBorder: "border-[#FCD34D]",
    iconColor: "text-[#92400E]",
    badgeBg: "bg-[#FEF3C7]",
    badgeText: "text-[#92400E]",
    badgeBorder: "border-[#FCD34D]",
    severityKey: "warning",
  },
  info: {
    boxBg: "bg-[#EFF6FF]",
    boxBorder: "border-[#BAE6FD]",
    iconColor: "text-[#0369A1]",
    badgeBg: "bg-[#EFF6FF]",
    badgeText: "text-[#0369A1]",
    badgeBorder: "border-[#BAE6FD]",
    severityKey: "info",
  },
};

function getAlertIcon(alertType: AlertType, className: string) {
  if (alertType === "very_dry") return <DrySoilIcon className={className} />;
  if (alertType === "sensor_offline") return <SensorOfflineIcon className={className} />;
  if (alertType === "heavy_rain") return <CloudRainIcon className={className} />;
  if (alertType === "session_due") return <ClockIcon className={className} />;
  if (alertType === "over_watering") return <DropIcon className={className} />;
  if (alertType === "drought_risk") return <AlertIcon className={className} />;
  return <BellIcon className={className} />;
}

function getSeverityConfig(severity: AlertSeverity) {
  if (Object.prototype.hasOwnProperty.call(SEVERITY_CONFIG, severity)) {
    return SEVERITY_CONFIG[severity];
  }
  return SEVERITY_CONFIG.info;
}

function getSeverityPillIcon(severity: AlertSeverity) {
  if (severity === "critical" || severity === "warning") {
    return <AlertIcon className="w-3.5 h-3.5" />;
  }
  return <BellIcon className="w-3.5 h-3.5" />;
}

export default function RecentAlerts({ alerts }: RecentAlertsProps) {
  const locale = useLocale();
  const speechLang: SpeechLanguage = locale === "hi" || locale === "kn" ? locale : "en";
  const tAlerts = useTranslations("alerts");
  const tAlertText = useTranslations("alerts.text");
  const tTimeAgo = useTranslations("alerts.timeAgo");
  // Show at most 3 alerts (backend already sorts active first, newest first)
  const items = alerts.slice(0, 3);

  return (
    <div className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col justify-between">
      {/* Header with Title and accessible link (>=56px tap target) */}
      <div className="flex items-center justify-between pb-2 border-b border-[#F2EFE4]">
        <div>
          <h3 className="text-xl font-semibold text-[#1B2D21] leading-tight">
            {tAlerts("recentTitle")}
          </h3>
          <p className="text-sm text-[#5F6E62] mt-0.5">{tAlerts("recentSubtitle")}</p>
        </div>
        <Link
          href="/alerts"
          className="inline-flex items-center justify-center min-h-[56px] px-3 text-sm font-semibold text-[#235334] hover:text-[#183B25] hover:underline focus:outline-none focus:ring-2 focus:ring-[#2E7D32]/30 rounded-xl"
        >
          {tAlerts("seeAll")} &rarr;
        </Link>
      </div>

      {items.length === 0 ? (
        <div className="flex items-center gap-3 py-4 text-sm font-medium text-[#5F6E62]">
          <div className="w-10 h-10 rounded-2xl bg-[#EAF5EB] border border-[#A3D9A5] flex items-center justify-center text-[#235334] shrink-0">
            <CheckIcon className="w-5 h-5" />
          </div>
          <span>{tAlerts("empty")}</span>
        </div>
      ) : (
        <div className="flex flex-col divide-y divide-[#F2EFE4]">
          {items.map((alert) => {
            const config = getSeverityConfig(alert.severity);
            const alertMessage = getAlertMessage(alert, tAlertText, locale);
            const alertAction = getAlertAction(alert, tAlertText, locale);
            const speechText = [alertMessage, alertAction].filter(Boolean).join("\n");
            return (
              <div
                key={alert.id}
                className={`flex items-start gap-3 py-3 first:pt-2.5 last:pb-0 min-w-0 ${
                  alert.status !== "active" ? "opacity-70" : ""
                }`}
              >
                <Link
                  href="/alerts"
                  className="flex-1 flex items-start gap-3.5 min-w-0 hover:bg-[#FAF7EE]/70 rounded-2xl px-1 -mx-1 transition-colors"
                >
                  {/* Left: 48px icon box */}
                  <div
                    className={`w-12 h-12 rounded-2xl ${config.boxBg} border ${config.boxBorder} flex items-center justify-center shrink-0`}
                  >
                    {getAlertIcon(alert.alert_type, `w-6 h-6 ${config.iconColor}`)}
                  </div>

                  {/* Middle: message, field name · time, severity pill */}
                  <div className="flex-1 min-w-0">
                    <p className="text-base font-semibold text-[#1B2D21] leading-snug break-words">
                      {alertMessage}
                    </p>

                    <p className="text-sm text-[#5F6E62] leading-tight mt-1">
                      {alert.field_name} · {formatAlertTimeAgo(alert.created_at, tTimeAgo)}
                    </p>

                    <div className="mt-2 flex items-center gap-2 flex-wrap">
                      <span
                        className={`inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold ${config.badgeBg} ${config.badgeText} border ${config.badgeBorder}`}
                      >
                        {getSeverityPillIcon(alert.severity)}
                        <span>{tAlerts(`severity.${config.severityKey}`)}</span>
                      </span>
                      {!alert.is_read && (
                        <span className="text-xs font-bold bg-[#235334] text-[#FAF7EE] px-2 py-0.5 rounded-full">
                          {tAlerts("newBadge")}
                        </span>
                      )}
                    </div>
                  </div>
                </Link>

                <SpeakerButton
                  text={speechText}
                  language={speechLang}
                  stopSignal={alert.is_read}
                  stopPropagation
                />
              </div>
            );
          })}
        </div>
      )}
    </div>
  );
}
