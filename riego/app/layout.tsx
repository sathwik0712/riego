import type { Metadata, Viewport } from "next";
import { Noto_Sans_Devanagari, Noto_Sans_Kannada } from "next/font/google";
import { NextIntlClientProvider } from "next-intl";
import { getLocale, getMessages, getTranslations } from "next-intl/server";
import "./globals.css";

const notoSansDevanagari = Noto_Sans_Devanagari({
  subsets: ["devanagari"],
  display: "swap",
  variable: "--font-noto-devanagari",
});

const notoSansKannada = Noto_Sans_Kannada({
  subsets: ["kannada"],
  display: "swap",
  variable: "--font-noto-kannada",
});

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#235334",
};

export async function generateMetadata(): Promise<Metadata> {
  const t = await getTranslations("metadata");
  return {
    title: "Riego",
    description: t("description"),
    icons: {
      icon: [
        { url: "/icons/icon-192.png", sizes: "192x192", type: "image/png" },
        { url: "/icons/icon-512.png", sizes: "512x512", type: "image/png" },
      ],
      apple: [
        { url: "/icons/apple-touch-icon.png", sizes: "180x180", type: "image/png" },
      ],
    },
    appleWebApp: {
      capable: true,
      title: "Riego",
      statusBarStyle: "default",
    },
  };
}

// Root layout: minimal shell providing html, body, fonts, and global styles
export default async function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  const locale = await getLocale();
  const messages = await getMessages();

  return (
    <html
      lang={locale}
      className={`h-full antialiased ${notoSansDevanagari.variable} ${notoSansKannada.variable}`}
    >
      <body className="min-h-full flex flex-col bg-[#FAF7EE] text-[#1B2D21] overflow-x-hidden">
        <NextIntlClientProvider locale={locale} messages={messages}>
          {children}
        </NextIntlClientProvider>
      </body>
    </html>
  );
}
