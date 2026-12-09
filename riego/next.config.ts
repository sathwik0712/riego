import type { NextConfig } from "next";
import withSerwistInit from "@serwist/next";
import createNextIntlPlugin from "next-intl/plugin";

const withNextIntl = createNextIntlPlugin("./i18n/request.ts");

const withSerwist = withSerwistInit({
  swSrc: "app/sw.ts",
  swDest: "public/sw.js",
  disable: process.env.NODE_ENV === "development",
  additionalPrecacheEntries: [
    { url: "/~offline", revision: crypto.randomUUID() },
  ],
});

const nextConfig: NextConfig = {
  experimental: {
    agentFeedback: true,
  },
  webpack: (config) => {
    const oneOfRule = config.module.rules.find((r: any) => r && r.oneOf);
    if (oneOfRule) {
      oneOfRule.oneOf.forEach((rule: any) => {
        if (rule.use && Array.isArray(rule.use)) {
          const hasCssLoader = rule.use.some(
            (u: any) =>
              (typeof u === "string" && u.includes("css-loader")) ||
              (u && u.loader && u.loader.includes("css-loader"))
          );
          if (hasCssLoader) {
            // Push @tailwindcss/turbopack as the first loader to run (rightmost in Webpack array)
            rule.use.push({
              loader: require.resolve("@tailwindcss/turbopack"),
            });
          }
        }
      });
    }
    return config;
  },
};

export default withSerwist(withNextIntl(nextConfig));
