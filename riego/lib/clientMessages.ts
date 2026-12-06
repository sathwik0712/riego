import enMessages from "../messages/en.json";
import hiMessages from "../messages/hi.json";
import knMessages from "../messages/kn.json";
import { LOCALE_COOKIE_NAME, SupportedLocale, isSupportedLocale } from "./locale";

type MessageDict = Record<string, unknown>;

const LOCALE_MESSAGES: Record<SupportedLocale, MessageDict> = {
  en: enMessages as MessageDict,
  hi: hiMessages as MessageDict,
  kn: knMessages as MessageDict,
};

function deepMerge(base: MessageDict, override: MessageDict): MessageDict {
  const result: MessageDict = { ...base };
  for (const [key, val] of Object.entries(override)) {
    if (
      val &&
      typeof val === "object" &&
      !Array.isArray(val) &&
      typeof result[key] === "object" &&
      result[key] !== null &&
      !Array.isArray(result[key])
    ) {
      result[key] = deepMerge(result[key] as MessageDict, val as MessageDict);
    } else if (val !== undefined) {
      result[key] = val;
    }
  }
  return result;
}

function getBrowserLocale(): SupportedLocale {
  if (typeof document === "undefined") return "en";
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(`${LOCALE_COOKIE_NAME}=`)) {
      const value = trimmed.slice(LOCALE_COOKIE_NAME.length + 1);
      if (isSupportedLocale(value)) return value;
    }
  }
  return "en";
}

function getByDot(obj: MessageDict, dotKey: string): unknown {
  return dotKey
    .split(".")
    .reduce<unknown>(
      (acc, k) =>
        acc && typeof acc === "object" ? (acc as MessageDict)[k] : undefined,
      obj
    );
}

export function tClient(
  key: string,
  values?: Record<string, string | number>
): string {
  const locale = getBrowserLocale();
  const merged =
    locale === "en"
      ? LOCALE_MESSAGES.en
      : deepMerge(LOCALE_MESSAGES.en, LOCALE_MESSAGES[locale]);

  const raw = getByDot(merged, key);
  if (typeof raw !== "string") return key;

  if (!values) return raw;
  return raw.replace(/\{(\w+)\}/g, (match, name) =>
    Object.prototype.hasOwnProperty.call(values, name)
      ? String(values[name])
      : match
  );
}
