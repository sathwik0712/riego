import { FieldReportData } from "./fieldReport";

const FORMULA_PREFIX_RE = /^[=+\-@\t\r]/;

/**
 * Sanitize and escape a single CSV cell.
 * Text cells starting with =, +, -, @, tab, or CR are prefixed with a single quote
 * to prevent spreadsheet formula injection.
 */
export function formatCsvCell(value: string | number | null | undefined): string {
  if (value === null || value === undefined) return "";
  if (typeof value === "number") {
    return Number.isFinite(value) ? String(value) : "";
  }
  let text = String(value);
  if (FORMULA_PREFIX_RE.test(text)) {
    text = `'${text}`;
  }
  if (/[",\r\n]/.test(text)) {
    return `"${text.replace(/"/g, '""')}"`;
  }
  return text;
}

/** Build UTF-8 BOM + CRLF CSV string for the daily summary table. */
export function buildFieldReportCsv(report: FieldReportData): string {
  const headers = [
    "field_id",
    "field_name",
    "date",
    "average_moisture_percent",
    "times_watered",
    "minutes_watered",
    "estimated_liters",
    "readings_count",
  ];

  const rows: string[] = [headers.join(",")];

  for (const row of report.daily) {
    const cells = [
      formatCsvCell(report.field.id),
      formatCsvCell(report.field.name),
      formatCsvCell(row.date),
      formatCsvCell(row.averageMoisturePercent),
      formatCsvCell(row.timesWatered),
      formatCsvCell(row.minutesWatered),
      formatCsvCell(row.estimatedLiters),
      formatCsvCell(row.readingsCount),
    ];
    rows.push(cells.join(","));
  }

  return `\uFEFF${rows.join("\r\n")}\r\n`;
}

/** Trigger browser download of the daily summary CSV and revoke the temporary object URL. */
export function downloadFieldReportCsv(report: FieldReportData): void {
  const csvContent = buildFieldReportCsv(report);
  const blob = new Blob([csvContent], { type: "text/csv;charset=utf-8;" });
  const url = URL.createObjectURL(blob);
  const filename = `riego-daily-field-${report.field.id}-${report.periodEnd}.csv`;

  const link = document.createElement("a");
  link.href = url;
  link.setAttribute("download", filename);
  link.style.display = "none";
  document.body.appendChild(link);
  try {
    link.click();
  } finally {
    document.body.removeChild(link);
    URL.revokeObjectURL(url);
  }
}
