// lib/format.ts
// Pure locale-aware formatting helpers for dates, times, and numbers.
// Maps app locales (en, hi, kn) to *-IN-u-nu-latn so Western digits are always used.

export type DateFormatStyle = "full" | "medium" | "shortDay" | "shortWeekday" | "lastUpdated";

const INTL_LOCALE_MAP: Record<string, string> = {
  en: "en-IN-u-nu-latn",
  hi: "hi-IN-u-nu-latn",
  kn: "kn-IN-u-nu-latn",
};

export function toIntlLocale(locale: string): string {
  return INTL_LOCALE_MAP[locale] ?? "en-IN-u-nu-latn";
}

function toValidDate(input: Date | string | number): Date | null {
  const d = input instanceof Date ? input : new Date(input);
  return isNaN(d.getTime()) ? null : d;
}

const DATE_STYLE_OPTIONS: Record<DateFormatStyle, Intl.DateTimeFormatOptions> = {
  full: {
    weekday: "long",
    year: "numeric",
    month: "long",
    day: "numeric",
  },
  medium: {
    day: "numeric",
    month: "short",
    year: "numeric",
  },
  shortDay: {
    month: "short",
    day: "numeric",
  },
  shortWeekday: {
    timeZone: "Asia/Kolkata",
    weekday: "short",
  },
  lastUpdated: {
    timeZone: "Asia/Kolkata",
    day: "numeric",
    month: "short",
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
  },
};

export function formatDate(
  date: Date | string | number,
  locale: string,
  style: DateFormatStyle = "medium",
  options?: Intl.DateTimeFormatOptions
): string {
  const d = toValidDate(date);
  if (!d) return String(date);

  const fmtOptions: Intl.DateTimeFormatOptions = {
    ...DATE_STYLE_OPTIONS[style],
    ...options,
  };

  try {
    return new Intl.DateTimeFormat(toIntlLocale(locale), fmtOptions).format(d);
  } catch {
    try {
      return d.toLocaleDateString("en-IN", fmtOptions);
    } catch {
      return String(date);
    }
  }
}

export interface FormatTimeOptions extends Intl.DateTimeFormatOptions {
  omitZeroMinutes?: boolean;
}

export function formatTime(
  date: Date | string | number,
  locale: string,
  options?: FormatTimeOptions
): string {
  const d = toValidDate(date);
  if (!d) return String(date);

  const { omitZeroMinutes = false, ...intlOptions } = options ?? {};
  const fmtOptions: Intl.DateTimeFormatOptions = {
    hour: "numeric",
    minute: "2-digit",
    hour12: true,
    ...intlOptions,
  };

  try {
    const formatter = new Intl.DateTimeFormat(toIntlLocale(locale), fmtOptions);
    if (!omitZeroMinutes) {
      return formatter.format(d);
    }

    const parts = formatter.formatToParts(d);
    const minutePart = parts.find((p) => p.type === "minute");
    if (minutePart && (minutePart.value === "00" || minutePart.value === "0")) {
      const zeroTime = parts
        .filter((p, idx) => {
          if (p.type === "minute") return false;
          // Drop the ":" literal immediately preceding the minute part
          if (
            p.type === "literal" &&
            p.value === ":" &&
            parts[idx + 1]?.type === "minute"
          ) {
            return false;
          }
          return true;
        })
        .map((p) => p.value)
        .join("");
      return zeroTime;
    }

    return formatter.format(d);
  } catch {
    try {
      return d.toLocaleTimeString("en-IN", fmtOptions);
    } catch {
      return String(date);
    }
  }
}

export function formatNumber(
  n: number,
  locale: string,
  options?: Intl.NumberFormatOptions
): string {
  if (typeof n !== "number" || !Number.isFinite(n)) {
    return String(n);
  }

  try {
    return new Intl.NumberFormat(toIntlLocale(locale), options).format(n);
  } catch {
    try {
      return n.toLocaleString("en-IN", options);
    } catch {
      return String(n);
    }
  }
}
