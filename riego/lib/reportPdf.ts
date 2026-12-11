import type { jsPDF } from "jspdf";
import { FieldReportData } from "./fieldReport";

const PAGE_WIDTH = 210;
const PAGE_HEIGHT = 297;
const MARGIN_X = 14;
const CONTENT_WIDTH = PAGE_WIDTH - MARGIN_X * 2;
const TOP_MARGIN = 16;
const FOOTER_Y = PAGE_HEIGHT - 10;
const MAX_Y = PAGE_HEIGHT - 18;

/**
 * jsPDF's built-in Helvetica font only supports basic Latin/WinAnsi.
 * Replace any unsupported character (e.g. Hindi/Kannada) with "?" so PDF output is never garbled.
 */
export function sanitizePdfText(value: string | null | undefined): string {
  if (!value) return "";
  return String(value)
    .replace(/[\r\n\t]+/g, " ")
    .replace(/[^\x20-\x7E]/g, "?");
}

function formatComparisonText(
  days: number,
  w: FieldReportData["wateringSummary"]
): string {
  if (w.comparison === "no_earlier" || w.previousTimes === 0) {
    return `No watering was recorded in the previous ${days} days.`;
  }
  const direction =
    w.comparison === "more"
      ? "more watering"
      : w.comparison === "less"
        ? "less watering"
        : "about the same watering";
  const prevLiters =
    w.previousEstimatedLiters !== null
      ? `, about ${w.previousEstimatedLiters} L (est.)`
      : "";
  return `Compared with the previous ${days} days: ${direction} (previous: ${w.previousTimes} times, ${w.previousMinutes} min${prevLiters}).`;
}

interface TableColumn {
  label: string;
  width: number;
  align?: "left" | "right";
}

function drawTableHeader(
  doc: jsPDF,
  columns: TableColumn[],
  y: number
): number {
  const rowHeight = 7;
  doc.setFillColor(35, 83, 52); // #235334
  doc.rect(MARGIN_X, y, CONTENT_WIDTH, rowHeight, "F");
  doc.setFont("helvetica", "bold");
  doc.setFontSize(8.5);
  doc.setTextColor(250, 247, 238); // #FAF7EE

  let x = MARGIN_X;
  for (const col of columns) {
    const text = sanitizePdfText(col.label);
    if (col.align === "right") {
      doc.text(text, x + col.width - 2, y + 4.8, { align: "right" });
    } else {
      doc.text(text, x + 2, y + 4.8);
    }
    x += col.width;
  }
  doc.setTextColor(27, 45, 33);
  return y + rowHeight;
}

function drawTable(
  doc: jsPDF,
  title: string,
  columns: TableColumn[],
  rows: string[][],
  emptyMessage: string,
  startY: number
): number {
  let y = startY;
  const rowHeight = 6.5;

  // Ensure heading + header + at least 1 row fit on current page
  if (y + 24 > MAX_Y) {
    doc.addPage();
    y = TOP_MARGIN;
  }

  doc.setFont("helvetica", "bold");
  doc.setFontSize(11);
  doc.setTextColor(27, 45, 33);
  doc.text(sanitizePdfText(title), MARGIN_X, y);
  y += 4;

  if (rows.length === 0) {
    doc.setFont("helvetica", "normal");
    doc.setFontSize(9.5);
    doc.setTextColor(95, 110, 98);
    doc.text(sanitizePdfText(emptyMessage), MARGIN_X, y + 4);
    return y + 10;
  }

  y = drawTableHeader(doc, columns, y);

  doc.setFont("helvetica", "normal");
  doc.setFontSize(8.5);

  for (let idx = 0; idx < rows.length; idx += 1) {
    if (y + rowHeight > MAX_Y) {
      doc.addPage();
      y = TOP_MARGIN;
      y = drawTableHeader(doc, columns, y);
      doc.setFont("helvetica", "normal");
      doc.setFontSize(8.5);
    }

    if (idx % 2 === 1) {
      doc.setFillColor(250, 247, 238);
      doc.rect(MARGIN_X, y, CONTENT_WIDTH, rowHeight, "F");
    }

    doc.setDrawColor(220, 214, 192);
    doc.line(MARGIN_X, y + rowHeight, MARGIN_X + CONTENT_WIDTH, y + rowHeight);

    doc.setTextColor(27, 45, 33);
    let x = MARGIN_X;
    const row = rows[idx];
    for (let c = 0; c < columns.length; c += 1) {
      const col = columns[c];
      const cellText = sanitizePdfText(row[c] ?? "");
      const clipped = doc.splitTextToSize(cellText, col.width - 3)[0] ?? "";
      if (col.align === "right") {
        doc.text(clipped, x + col.width - 2, y + 4.5, { align: "right" });
      } else {
        doc.text(clipped, x + 2, y + 4.5);
      }
      x += col.width;
    }

    y += rowHeight;
  }

  return y + 6;
}

function drawWateringChart(
  doc: jsPDF,
  report: FieldReportData,
  startY: number
): number {
  const chartHeight = 36;
  const blockHeight = chartHeight + 24;
  let y = startY;

  if (y + blockHeight > MAX_Y) {
    doc.addPage();
    y = TOP_MARGIN;
  }

  doc.setFont("helvetica", "bold");
  doc.setFontSize(11);
  doc.setTextColor(27, 45, 33);
  doc.text("Daily watering (minutes)", MARGIN_X, y);
  y += 4;

  const plotX = MARGIN_X + 8;
  const plotW = CONTENT_WIDTH - 10;
  const plotY = y + 4;
  const plotH = chartHeight - 8;

  doc.setDrawColor(220, 214, 192);
  doc.setFillColor(250, 247, 238);
  doc.rect(MARGIN_X, y, CONTENT_WIDTH, chartHeight, "FD");

  const maxMinutes = Math.max(
    10,
    ...report.daily.map((d) => d.minutesWatered)
  );
  const count = report.daily.length;
  const slotW = plotW / Math.max(1, count);
  const barW = Math.min(8, Math.max(2, slotW * 0.65));

  // Baseline
  doc.setDrawColor(180, 175, 155);
  doc.line(plotX, plotY + plotH, plotX + plotW, plotY + plotH);

  // Y max label
  doc.setFont("helvetica", "normal");
  doc.setFontSize(7);
  doc.setTextColor(95, 110, 98);
  doc.text(String(maxMinutes), MARGIN_X + 6, plotY + 2, { align: "right" });
  doc.text("0", MARGIN_X + 6, plotY + plotH, { align: "right" });

  const labelStep = count > 10 ? 5 : 1;

  for (let i = 0; i < count; i += 1) {
    const d = report.daily[i];
    const centerX = plotX + slotW * i + slotW / 2;
    if (d.minutesWatered > 0) {
      const h = Math.max(1.5, (d.minutesWatered / maxMinutes) * (plotH - 4));
      doc.setFillColor(35, 83, 52); // #235334
      doc.rect(centerX - barW / 2, plotY + plotH - h, barW, h, "F");

      if (count <= 14 || d.minutesWatered > 0) {
        doc.setFontSize(6.5);
        doc.setTextColor(27, 45, 33);
        doc.text(String(d.minutesWatered), centerX, plotY + plotH - h - 1, {
          align: "center",
        });
      }
    }

    if (i % labelStep === 0 || i === count - 1) {
      doc.setFontSize(6.5);
      doc.setTextColor(95, 110, 98);
      doc.text(d.date.slice(5), centerX, plotY + plotH + 4, { align: "center" });
    }
  }

  y += chartHeight + 4;
  doc.setFont("helvetica", "normal");
  doc.setFontSize(8);
  doc.setTextColor(95, 110, 98);
  doc.text(
    "Legend: Dark green bars show total minutes watered per IST day.",
    MARGIN_X,
    y
  );

  return y + 6;
}

function drawMoistureChart(
  doc: jsPDF,
  report: FieldReportData,
  startY: number
): number {
  const chartHeight = 40;
  const blockHeight = chartHeight + 24;
  let y = startY;

  if (y + blockHeight > MAX_Y) {
    doc.addPage();
    y = TOP_MARGIN;
  }

  doc.setFont("helvetica", "bold");
  doc.setFontSize(11);
  doc.setTextColor(27, 45, 33);
  doc.text("Daily average soil moisture (%)", MARGIN_X, y);
  y += 4;

  const plotX = MARGIN_X + 10;
  const plotW = CONTENT_WIDTH - 12;
  const plotY = y + 3;
  const plotH = chartHeight - 10;

  // Threshold bands: Good >= 60, Okay 30..60, Dry < 30
  const y60 = plotY + plotH * (1 - 60 / 100);
  const y30 = plotY + plotH * (1 - 30 / 100);

  doc.setFillColor(234, 245, 235); // Good light green
  doc.rect(plotX, plotY, plotW, y60 - plotY, "F");
  doc.setFillColor(254, 243, 199); // Okay light amber
  doc.rect(plotX, y60, plotW, y30 - y60, "F");
  doc.setFillColor(254, 226, 226); // Dry light red
  doc.rect(plotX, y30, plotW, plotY + plotH - y30, "F");

  doc.setDrawColor(220, 214, 192);
  doc.rect(plotX, plotY, plotW, plotH, "S");

  // 30% and 60% lines
  doc.setDrawColor(217, 119, 6);
  doc.line(plotX, y60, plotX + plotW, y60);
  doc.setDrawColor(220, 38, 38);
  doc.line(plotX, y30, plotX + plotW, y30);

  doc.setFont("helvetica", "normal");
  doc.setFontSize(6.5);
  doc.setTextColor(95, 110, 98);
  doc.text("100%", MARGIN_X + 8, plotY + 2, { align: "right" });
  doc.text("60%", MARGIN_X + 8, y60 + 1, { align: "right" });
  doc.text("30%", MARGIN_X + 8, y30 + 1, { align: "right" });
  doc.text("0%", MARGIN_X + 8, plotY + plotH, { align: "right" });

  const count = report.daily.length;
  const slotW = plotW / Math.max(1, count);
  const labelStep = count > 10 ? 5 : 1;

  let prevPt: { x: number; y: number } | null = null;
  for (let i = 0; i < count; i += 1) {
    const d = report.daily[i];
    const centerX = plotX + slotW * i + slotW / 2;

    if (d.averageMoisturePercent !== null) {
      const clamped = Math.min(100, Math.max(0, d.averageMoisturePercent));
      const ptY = plotY + plotH * (1 - clamped / 100);

      if (prevPt) {
        doc.setDrawColor(35, 83, 52);
        doc.setLineWidth(0.5);
        doc.line(prevPt.x, prevPt.y, centerX, ptY);
        doc.setLineWidth(0.2);
      }
      doc.setFillColor(35, 83, 52);
      doc.circle(centerX, ptY, 1, "F");

      if (count <= 14 || i === count - 1) {
        doc.setFontSize(6);
        doc.setTextColor(27, 45, 33);
        doc.text(`${Math.round(clamped)}%`, centerX, Math.max(plotY + 2.5, ptY - 2), {
          align: "center",
        });
      }
      prevPt = { x: centerX, y: ptY };
    } else {
      prevPt = null;
    }

    if (i % labelStep === 0 || i === count - 1) {
      doc.setFontSize(6.5);
      doc.setTextColor(95, 110, 98);
      doc.text(d.date.slice(5), centerX, plotY + plotH + 4, { align: "center" });
    }
  }

  y += chartHeight + 4;
  doc.setFont("helvetica", "normal");
  doc.setFontSize(8);
  doc.setTextColor(95, 110, 98);
  doc.text(
    "Legend: Red = Dry (below 30%) | Amber = Okay (30-60%) | Green = Good (60% and above).",
    MARGIN_X,
    y
  );

  return y + 6;
}

/** Generate and download an A4 portrait English PDF report using dynamic import("jspdf"). */
export async function downloadFieldReportPdf(report: FieldReportData): Promise<void> {
  const { jsPDF: JsPDF } = await import("jspdf");
  const doc = new JsPDF({
    orientation: "portrait",
    unit: "mm",
    format: "a4",
  });

  let y = TOP_MARGIN;

  // Header
  doc.setFont("helvetica", "bold");
  doc.setFontSize(16);
  doc.setTextColor(35, 83, 52);
  doc.text("Riego field report", MARGIN_X, y);
  y += 6;

  doc.setFont("helvetica", "bold");
  doc.setFontSize(12);
  doc.setTextColor(27, 45, 33);
  doc.text(sanitizePdfText(report.field.name), MARGIN_X, y);
  y += 5;

  doc.setFont("helvetica", "normal");
  doc.setFontSize(9);
  doc.setTextColor(95, 110, 98);
  doc.text(
    sanitizePdfText(
      `Period: ${report.periodStart} to ${report.periodEnd} (IST, last ${report.days} days)   |   Generated: ${report.generatedAtIst}`
    ),
    MARGIN_X,
    y
  );
  y += 4;

  doc.setDrawColor(220, 214, 192);
  doc.line(MARGIN_X, y, MARGIN_X + CONTENT_WIDTH, y);
  y += 6;

  // Field information block
  doc.setFont("helvetica", "bold");
  doc.setFontSize(11);
  doc.setTextColor(27, 45, 33);
  doc.text("Field information", MARGIN_X, y);
  y += 5;

  const pumpText =
    report.field.pumpFlowRateLph !== null
      ? `${report.field.pumpFlowRateLph} L/h${report.field.pumpFlowSourceLabel ? ` (${report.field.pumpFlowSourceLabel})` : ""}`
      : "Not set";

  const infoLines: Array<[string, string]> = [
    ["Crop", report.field.crop || "-"],
    ["Growth stage", report.field.growthStage || "-"],
    ["Sowing date", report.field.sowingDate || "-"],
    ["Area", report.field.areaWithUnit || "-"],
    ["Sensor device ID", report.field.sensorDeviceId || "No sensor connected"],
    ["Pump flow rate", pumpText],
  ];
  if (report.field.locationText) {
    infoLines.push(["Location", report.field.locationText]);
  }

  doc.setFontSize(9);
  for (const [label, val] of infoLines) {
    doc.setFont("helvetica", "bold");
    doc.setTextColor(95, 110, 98);
    doc.text(sanitizePdfText(`${label}:`), MARGIN_X, y);
    doc.setFont("helvetica", "normal");
    doc.setTextColor(27, 45, 33);
    doc.text(sanitizePdfText(val), MARGIN_X + 38, y);
    y += 4.8;
  }
  y += 3;

  // Summary block
  doc.setFont("helvetica", "bold");
  doc.setFontSize(11);
  doc.setTextColor(27, 45, 33);
  doc.text("Summary", MARGIN_X, y);
  y += 5;

  const m = report.moistureSummary;
  const moistureSummaryLine =
    m.readingsCount > 0
      ? `Soil moisture: Avg ${m.average}% (Min ${m.min}%, Max ${m.max}%, Latest ${m.latest}%) across ${m.readingsCount} readings on ${m.daysWithReadings} days.`
      : "Soil moisture: No readings recorded in this period.";

  const w = report.wateringSummary;
  const litersPart =
    w.estimatedLiters !== null ? `, about ${w.estimatedLiters} L (est.)` : "";
  const comparisonLine = formatComparisonText(report.days, w);
  const wateringSummaryLine =
    w.times > 0
      ? `Watering: ${w.times} times, ${w.minutes} minutes total${litersPart}. ${comparisonLine}`
      : `Watering: No watering recorded in this period. ${comparisonLine}`;

  doc.setFont("helvetica", "normal");
  doc.setFontSize(9);
  doc.setTextColor(27, 45, 33);
  const mLines = doc.splitTextToSize(sanitizePdfText(moistureSummaryLine), CONTENT_WIDTH);
  doc.text(mLines, MARGIN_X, y);
  y += mLines.length * 4.5 + 1.5;

  const wLines = doc.splitTextToSize(sanitizePdfText(wateringSummaryLine), CONTENT_WIDTH);
  doc.text(wLines, MARGIN_X, y);
  y += wLines.length * 4.5 + 4;

  // Charts
  y = drawMoistureChart(doc, report, y);
  y = drawWateringChart(doc, report, y);

  // Daily summary table
  const dailyCols: TableColumn[] = [
    { label: "Date (IST)", width: 32 },
    { label: "Avg moisture %", width: 34, align: "right" },
    { label: "Times", width: 22, align: "right" },
    { label: "Minutes", width: 26, align: "right" },
    { label: "Litres (est.)", width: 38, align: "right" },
    { label: "Readings", width: 30, align: "right" },
  ];
  const dailyRows = report.daily.map((d) => [
    d.date,
    d.averageMoisturePercent !== null ? `${d.averageMoisturePercent}%` : "-",
    String(d.timesWatered),
    String(d.minutesWatered),
    d.estimatedLiters !== null ? `${d.estimatedLiters} L (est.)` : "-",
    String(d.readingsCount),
  ]);
  y = drawTable(doc, "Daily summary", dailyCols, dailyRows, "No days in period.", y);

  // Watering list table
  const wateringCols: TableColumn[] = [
    { label: "Date (IST)", width: 32 },
    { label: "Time", width: 22 },
    { label: "Minutes", width: 26, align: "right" },
    { label: "Litres (est.)", width: 42, align: "right" },
    { label: "Recorded by", width: 60 },
  ];
  const wateringRows = report.wateringList.map((item) => [
    item.date,
    item.time,
    `${item.minutes} min`,
    item.estimatedLiters !== null ? `${item.estimatedLiters} L (est.)` : "-",
    item.recordedBy,
  ]);
  y = drawTable(
    doc,
    "Watering log",
    wateringCols,
    wateringRows,
    "No watering recorded in this period.",
    y
  );

  // Alerts list table
  const alertCols: TableColumn[] = [
    { label: "Type", width: 34 },
    { label: "Severity", width: 24 },
    { label: "Status", width: 24 },
    { label: "Created (IST)", width: 50 },
    { label: "Resolved (IST)", width: 50 },
  ];
  const alertRows = report.alertsList.map((a) => [
    a.type,
    a.severity,
    a.status,
    a.created,
    a.resolved ?? "-",
  ]);
  drawTable(
    doc,
    "Alerts",
    alertCols,
    alertRows,
    "No alerts created for this field in this period.",
    y
  );

  // Page numbers & footer on every page
  const totalPages = doc.getNumberOfPages();
  for (let p = 1; p <= totalPages; p += 1) {
    doc.setPage(p);
    doc.setDrawColor(220, 214, 192);
    doc.line(MARGIN_X, FOOTER_Y - 4, MARGIN_X + CONTENT_WIDTH, FOOTER_Y - 4);
    doc.setFont("helvetica", "normal");
    doc.setFontSize(8);
    doc.setTextColor(95, 110, 98);
    doc.text("Litre figures are estimates.", MARGIN_X, FOOTER_Y);
    doc.text(`Page ${p} of ${totalPages}`, PAGE_WIDTH - MARGIN_X, FOOTER_Y, {
      align: "right",
    });
  }

  doc.save(`riego-report-field-${report.field.id}-${report.periodEnd}.pdf`);
}
