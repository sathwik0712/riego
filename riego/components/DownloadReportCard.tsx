"use client";

import { useEffect, useRef, useState } from "react";
import { useTranslations } from "next-intl";
import {
  ApiError,
  getAlerts,
  getIrrigationLog,
  getSensorHistory,
} from "../lib/api";
import { buildFieldReportData } from "../lib/fieldReport";
import { downloadFieldReportCsv } from "../lib/reportCsv";
import { downloadFieldReportPdf } from "../lib/reportPdf";
import { BackendField } from "../lib/types";
import ErrorNotice from "./ErrorNotice";
import { AlertIcon, CheckIcon, ClockIcon, DownloadIcon } from "./icons";

interface DownloadReportCardProps {
  field: BackendField;
}

type ReportPeriod = 7 | 30;
type ReportFormat = "pdf" | "csv";

export default function DownloadReportCard({ field }: DownloadReportCardProps) {
  const t = useTranslations("fieldDetail");
  const tRoot = useTranslations();

  const [days, setDays] = useState<ReportPeriod>(7);
  const [preparing, setPreparing] = useState<ReportFormat | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [lastAttempt, setLastAttempt] = useState<ReportFormat | null>(null);
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [mostlyEmptyNote, setMostlyEmptyNote] = useState(false);

  const successTimerRef = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (successTimerRef.current) {
        clearTimeout(successTimerRef.current);
      }
    };
  }, []);

  const handleDownload = async (format: ReportFormat) => {
    if (preparing) return;

    if (successTimerRef.current) {
      clearTimeout(successTimerRef.current);
      successTimerRef.current = null;
    }

    setPreparing(format);
    setErrorMsg(null);
    setSuccessMsg(null);
    setMostlyEmptyNote(false);
    setLastAttempt(format);

    try {
      const [historyRes, logsRes, alertsRes] = await Promise.all([
        getSensorHistory(field.id, days * 24),
        getIrrigationLog(field.id, days * 2),
        getAlerts(),
      ]);

      const report = buildFieldReportData(
        field,
        historyRes.readings ?? [],
        logsRes.logs ?? [],
        alertsRes.alerts ?? [],
        days,
        new Date()
      );

      if (report.isMostlyEmpty) {
        setMostlyEmptyNote(true);
      }

      if (format === "pdf") {
        await downloadFieldReportPdf(report);
      } else {
        downloadFieldReportCsv(report);
      }

      setSuccessMsg(t("reportSuccess"));
      successTimerRef.current = setTimeout(() => {
        setSuccessMsg(null);
      }, 5000);
    } catch (err: unknown) {
      setErrorMsg(
        err instanceof ApiError ? err.message : tRoot("apiErrors.generic")
      );
    } finally {
      setPreparing(null);
    }
  };

  const isBusy = preparing !== null;

  return (
    <section className="bg-white rounded-3xl p-6 border border-[#DCD6C0] shadow-sm flex flex-col gap-4 min-w-0">
      <div className="min-w-0">
        <h2 className="text-xl font-semibold text-[#1B2D21] break-words">
          {t("reportTitle")}
        </h2>
        <p className="text-sm text-[#5F6E62] mt-1 break-words">
          {t("reportEnglishNote")}
        </p>
      </div>

      {/* Period selector chips */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-2.5 min-w-0">
        {([7, 30] as const).map((optionDays) => {
          const isSelected = days === optionDays;
          const label =
            optionDays === 7
              ? t("reportLast7Days")
              : t("reportLast30Days");
          return (
            <button
              key={optionDays}
              type="button"
              disabled={isBusy}
              aria-pressed={isSelected}
              onClick={() => {
                setDays(optionDays);
                setErrorMsg(null);
                setMostlyEmptyNote(false);
              }}
              className={`w-full min-h-[56px] px-4 py-3 rounded-2xl border font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition-all cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed ${
                isSelected
                  ? "bg-[#EAF5EB] border-[#235334] text-[#235334]"
                  : "bg-[#FAF7EE] hover:bg-[#F2EDDC] border-[#DCD6C0] text-[#5F6E62]"
              }`}
            >
              {isSelected ? (
                <CheckIcon className="w-5 h-5 shrink-0" />
              ) : (
                <ClockIcon className="w-5 h-5 shrink-0" />
              )}
              <span className="break-words">{label}</span>
            </button>
          );
        })}
      </div>

      {/* Download buttons */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 min-w-0">
        <button
          type="button"
          disabled={isBusy}
          onClick={() => handleDownload("pdf")}
          className="w-full min-h-[56px] px-4 py-3 rounded-2xl bg-[#235334] hover:bg-[#1A3E27] active:scale-95 text-[#FAF7EE] font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition-all shadow-sm cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
        >
          {preparing === "pdf" ? (
            <>
              <span
                className="w-5 h-5 rounded-full border-2 border-[#FAF7EE]/40 border-t-[#FAF7EE] motion-safe:animate-spin shrink-0"
                aria-hidden="true"
              />
              <span className="break-words">{t("reportPreparing")}</span>
            </>
          ) : (
            <>
              <DownloadIcon className="w-5 h-5 shrink-0" />
              <span className="break-words">{t("reportDownloadPdf")}</span>
            </>
          )}
        </button>

        <button
          type="button"
          disabled={isBusy}
          onClick={() => handleDownload("csv")}
          className="w-full min-h-[56px] px-4 py-3 rounded-2xl bg-[#FAF7EE] hover:bg-[#F2EDDC] active:scale-95 border border-[#DCD6C0] text-[#235334] font-bold text-sm sm:text-base flex items-center justify-center gap-2 transition-all cursor-pointer disabled:opacity-60 disabled:cursor-not-allowed"
        >
          {preparing === "csv" ? (
            <>
              <span
                className="w-5 h-5 rounded-full border-2 border-[#235334]/30 border-t-[#235334] motion-safe:animate-spin shrink-0"
                aria-hidden="true"
              />
              <span className="break-words">{t("reportPreparing")}</span>
            </>
          ) : (
            <>
              <DownloadIcon className="w-5 h-5 shrink-0" />
              <span className="break-words">{t("reportDownloadCsv")}</span>
            </>
          )}
        </button>
      </div>

      {mostlyEmptyNote && (
        <div
          role="status"
          className="p-3.5 rounded-2xl bg-[#FEF3C7] border border-[#FCD34D] text-[#92400E] text-sm font-medium flex items-center gap-2 min-w-0"
        >
          <AlertIcon className="w-4 h-4 shrink-0" />
          <span className="break-words">{t("reportEmptyNote")}</span>
        </div>
      )}

      {successMsg && (
        <div
          role="status"
          className="p-3.5 rounded-2xl bg-[#EAF5EB] border border-[#A3D9A5] text-[#1E5128] text-sm font-medium flex items-center gap-2 min-w-0"
        >
          <CheckIcon className="w-4 h-4 shrink-0" />
          <span className="break-words">{successMsg}</span>
        </div>
      )}

      {errorMsg && (
        <ErrorNotice
          message={errorMsg}
          onRetry={() => handleDownload(lastAttempt ?? "pdf")}
        />
      )}
    </section>
  );
}
