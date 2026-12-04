import type { Metadata, Viewport } from "next";
import "./globals.css";

export const viewport: Viewport = {
  width: "device-width",
  initialScale: 1,
  themeColor: "#235334",
};

export const metadata: Metadata = {
  title: "Riego - Smart Irrigation for Farmers",
  description:
    "AI-Powered Smart Irrigation Platform for Smallholder Farmers. Real-time soil moisture and weather recommendations.",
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

// Root layout: minimal shell providing html, body, fonts, and global styles
export default function RootLayout({
  children,
}: {
  children: React.ReactNode;
}) {
  return (
    <html lang="en" className="h-full antialiased">
      <body className="min-h-full flex flex-col bg-[#FAF7EE] text-[#1B2D21] overflow-x-hidden">
        {children}
      </body>
    </html>
  );
}
