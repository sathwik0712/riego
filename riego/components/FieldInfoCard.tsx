"use client";

import { ReactNode } from "react";
import { useTranslations } from "next-intl";
import { formatDate, formatNumber, formatTime } from "../lib/format";
import { translateOptionValue } from "../lib/optionLabels";
import { BackendField, FieldConditions } from "../lib/types";
import {
  CheckIcon,
  ClockIcon,
  DropIcon,
  DrySoilIcon,
  LeafIcon,
  MapPinIcon,
  SensorOfflineIcon,
  SignalIcon,
  SproutIcon,
  TankIcon,
  ZapIcon,
} from "./icons";

interface FieldInfoCardProps {
  field: BackendField;
  conditions: FieldConditions | null;
  locale: string;
}

function InfoRow({
  icon,
  label,
  value,
  badge,
  wrapAll = false,
}: {
  icon: ReactNode;
  label: string;
  value: string;
  badge?: string | null;
  wrapAll?: boolean;
}) {
  return (
    <div className="rounded-2xl bg-[#FAF7EE] border border-[#DCD6C0] p-4 flex items-start gap-3 min-w-0">
      <div className="w-9 h-9 rounded-xl bg-white border border-[#DCD6C0] flex items-center justify-center text-[#235334] shrink-0 mt-0.5">
        {icon}
      </div>
      <div className="min-w-0 flex-1">
        <p className="text-xs font-semibold text-[#5F6E62] break-words">
          {label}
        </p>
        <p
          className={`text-base font-bold text-[#1B2D21] mt-0.5 leading-snug ${
            wrapAll ? "break-all" : "break-words"
          }`}
        >
          {value}
        </p>
        {badge && (
          <span className="inline-flex items-center mt-1.5 px-2.5 py-0.5 rounded-full text-xs font-semibold bg-white text-[#235334] border border-[#DCD6C0] break-words">
            {badge}
          </span>
        )}
      </div>
    </div>
  );
}

function daysSinceSowing(sowingDateStr: string): number | null {
  const parts = sowingDateStr.split("-");
  if (parts.length !== 3) return null;
  const year = Number(parts[0]);
  const month = Number(parts[1]);
  const day = Number(parts[2]);
  if (!year || !month || !day) return null;

  const now = new Date();
  const todayUtc = Date.UTC(now.getFullYear(), now.getMonth(), now.getDate());
  const sownUtc = Date.UTC(year, month - 1, day);
  const diffDays = Math.floor((todayUtc - sownUtc) / 86_400_000);
  return diffDays >= 0 ? diffDays : null;
}

export default function FieldInfoCard({
  field,
  conditions,
  locale,
}: FieldInfoCardProps) {
  const t = useTranslations("fieldDetail");
  const tRoot = useTranslations();
  const tFieldCard = useTranslations("fieldCard");
  const tFieldStatus = useTranslations("fieldStatus");

  const cropText = translateOptionValue(field.crop, tRoot);
  const stageText = translateOptionValue(field.growth_stage, tRoot);
  const soilText = translateOptionValue(field.soil_type, tRoot);
  const waterSourceText = translateOptionValue(field.water_source, tRoot);
  const irrigationMethodText = translateOptionValue(field.irrigation_method, tRoot);

  const areaUnitLabel =
    field.area_unit === "acres"
      ? tRoot("options.areaUnit.acres.label")
      : field.area_unit === "guntas"
      ? tRoot("options.areaUnit.guntas.label")
      : field.area_unit;
  const areaValue =
    typeof field.area === "number" && Number.isFinite(field.area)
      ? `${formatNumber(field.area, locale)} ${areaUnitLabel}`
      : "";

  const sowingDays = field.sowing_date ? daysSinceSowing(field.sowing_date) : null;
  const sowingValue = field.sowing_date
    ? formatDate(field.sowing_date, locale, "medium")
    : "";
  const sowingBadge =
    sowingDays !== null ? t("daysAfterSowing", { count: sowingDays }) : null;

  const isRainFed =
    typeof field.water_source === "string" &&
    field.water_source.toLowerCase().includes("rain");
  const hasPumpFlow =
    typeof field.pump_flow_rate === "number" &&
    Number.isFinite(field.pump_flow_rate) &&
    field.pump_flow_rate > 0;
  const hasPumpHp =
    typeof field.pump_hp === "number" &&
    Number.isFinite(field.pump_hp) &&
    field.pump_hp > 0;

  let pumpValue = "";
  let pumpBadge: string | null = null;
  if (hasPumpFlow || hasPumpHp) {
    const parts: string[] = [];
    if (hasPumpFlow) {
      parts.push(
        t("pumpFlowValue", { rate: formatNumber(field.pump_flow_rate!, locale) })
      );
    }
    if (hasPumpHp) {
      parts.push(t("pumpHpValue", { hp: formatNumber(field.pump_hp!, locale) }));
    }
    pumpValue = parts.join(" · ");

    if (field.pump_flow_source === "typed") {
      pumpBadge = t("pumpSourceTyped");
    } else if (field.pump_flow_source === "estimated_from_hp") {
      pumpBadge = t("pumpSourceEstimated");
    } else if (field.pump_flow_source === "default") {
      pumpBadge = t("pumpSourceDefault");
    }
  } else if (isRainFed) {
    pumpValue = t("noPumpRainFed");
  }

  const rawDeviceId = field.device_id;
  const validDeviceId =
    field.has_sensor &&
    typeof rawDeviceId === "string" &&
    rawDeviceId.trim() !== "" &&
    rawDeviceId.trim() !== "null"
      ? rawDeviceId.trim()
      : null;

  const measuredAt = conditions?.soil_moisture?.measured_at;
  const lastReadingValue = measuredAt
    ? `${formatDate(measuredAt, locale, "medium")} · ${formatTime(measuredAt, locale)}`
    : tFieldStatus("noReadingYet");

  const registeredValue = field.registered_at
    ? formatDate(field.registered_at, locale, "medium")
    : "";

  return (
    <section className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-4 min-w-0">
      <h2 className="text-xl font-semibold text-[#1B2D21] break-words">
        {t("infoTitle")}
      </h2>

      <div className="grid grid-cols-1 md:grid-cols-2 gap-3 min-w-0">
        {cropText && (
          <InfoRow
            icon={<SproutIcon className="w-5 h-5" />}
            label={t("cropLabel")}
            value={cropText}
          />
        )}

        {stageText && (
          <InfoRow
            icon={<LeafIcon className="w-5 h-5" />}
            label={tFieldCard("stageLabel")}
            value={stageText}
          />
        )}

        {sowingValue && (
          <InfoRow
            icon={<ClockIcon className="w-5 h-5" />}
            label={t("sowingDateLabel")}
            value={sowingValue}
            badge={sowingBadge}
          />
        )}

        {areaValue && (
          <InfoRow
            icon={<MapPinIcon className="w-5 h-5" />}
            label={tFieldCard("areaLabel")}
            value={areaValue}
          />
        )}

        {soilText && (
          <InfoRow
            icon={<DrySoilIcon className="w-5 h-5" />}
            label={t("soilTypeLabel")}
            value={soilText}
          />
        )}

        {waterSourceText && (
          <InfoRow
            icon={<TankIcon className="w-5 h-5" />}
            label={t("waterSourceLabel")}
            value={waterSourceText}
          />
        )}

        {irrigationMethodText && (
          <InfoRow
            icon={<DropIcon className="w-5 h-5" />}
            label={t("irrigationMethodLabel")}
            value={irrigationMethodText}
          />
        )}

        {pumpValue && (
          <InfoRow
            icon={<ZapIcon className="w-5 h-5" />}
            label={t("pumpLabel")}
            value={pumpValue}
            badge={pumpBadge}
          />
        )}

        <InfoRow
          icon={
            validDeviceId ? (
              <SignalIcon className="w-5 h-5" />
            ) : (
              <SensorOfflineIcon className="w-5 h-5 text-[#5F6E62]" />
            )
          }
          label={tFieldCard("sensorLabel")}
          value={validDeviceId ?? t("noSensorConnected")}
          wrapAll={Boolean(validDeviceId)}
        />

        <InfoRow
          icon={<ClockIcon className="w-5 h-5" />}
          label={tFieldCard("lastReadingLabel")}
          value={lastReadingValue}
        />

        {registeredValue && (
          <InfoRow
            icon={<CheckIcon className="w-5 h-5" />}
            label={t("registeredLabel")}
            value={registeredValue}
          />
        )}
      </div>
    </section>
  );
}
