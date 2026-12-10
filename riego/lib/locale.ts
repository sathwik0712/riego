export const SUPPORTED_LOCALES = ["en", "hi", "kn"] as const;
export type SupportedLocale = (typeof SUPPORTED_LOCALES)[number];

export const LOCALE_COOKIE_NAME = "riego_locale";

export function isSupportedLocale(
  value: string | null | undefined
): value is SupportedLocale {
  return SUPPORTED_LOCALES.includes(value as SupportedLocale);
}

export function hasLocaleCookie(): boolean {
  if (typeof document === "undefined") return false;
  return document.cookie
    .split(";")
    .some((part) => part.trim().startsWith(`${LOCALE_COOKIE_NAME}=`));
}

export function setLocaleCookie(locale: string): void {
  if (typeof document === "undefined" || !isSupportedLocale(locale)) return;
  document.cookie = `${LOCALE_COOKIE_NAME}=${locale}; path=/; max-age=31536000; SameSite=Lax`;
}

export function getLocaleFromCookie(): SupportedLocale {
  if (typeof document === "undefined") return "en";
  const parts = document.cookie.split(";");
  for (const part of parts) {
    const trimmed = part.trim();
    if (trimmed.startsWith(`${LOCALE_COOKIE_NAME}=`)) {
      const value = trimmed.slice(LOCALE_COOKIE_NAME.length + 1);
      if (isSupportedLocale(value)) {
        return value;
      }
    }
  }
  return "en";
}
