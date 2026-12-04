import { cookies } from "next/headers";
import { getRequestConfig } from "next-intl/server";

const SUPPORTED_LOCALES = ["en", "hi", "kn"] as const;
type SupportedLocale = (typeof SUPPORTED_LOCALES)[number];
const DEFAULT_LOCALE: SupportedLocale = "en";
const LOCALE_COOKIE = "riego_locale";

function isSupportedLocale(val: string | undefined): val is SupportedLocale {
  return SUPPORTED_LOCALES.includes(val as SupportedLocale);
}

function deepMerge(
  base: Record<string, unknown>,
  override: Record<string, unknown>
): Record<string, unknown> {
  const result: Record<string, unknown> = { ...base };
  for (const key of Object.keys(override)) {
    const baseVal = base[key];
    const overVal = override[key];
    if (
      baseVal &&
      overVal &&
      typeof baseVal === "object" &&
      typeof overVal === "object" &&
      !Array.isArray(baseVal) &&
      !Array.isArray(overVal)
    ) {
      result[key] = deepMerge(
        baseVal as Record<string, unknown>,
        overVal as Record<string, unknown>
      );
    } else if (overVal !== undefined) {
      result[key] = overVal;
    }
  }
  return result;
}

export default getRequestConfig(async () => {
  const cookieStore = await cookies();
  const raw = cookieStore.get(LOCALE_COOKIE)?.value;
  const locale: SupportedLocale = isSupportedLocale(raw) ? raw : DEFAULT_LOCALE;

  const enMessages = (await import("../messages/en.json")).default as Record<string, unknown>;
  if (locale === "en") {
    return {
      locale,
      messages: enMessages,
    };
  }

  const localeMessages = (await import(`../messages/${locale}.json`)).default as Record<
    string,
    unknown
  >;

  return {
    locale,
    messages: deepMerge(enMessages, localeMessages),
  };
});
