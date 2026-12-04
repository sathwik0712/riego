import type { PrecacheEntry, RuntimeCaching, SerwistGlobalConfig } from "serwist";
import {
  CacheFirst,
  ExpirationPlugin,
  NetworkFirst,
  NetworkOnly,
  Serwist,
  StaleWhileRevalidate,
} from "serwist";

declare global {
  interface WorkerGlobalScope extends SerwistGlobalConfig {
    __SW_MANIFEST: (PrecacheEntry | string)[] | undefined;
  }
}

declare const self: ServiceWorkerGlobalScope;

// Backend API origin (must match riego/lib/api.ts) — NEVER cached
const API_BASE_URL = (process.env.NEXT_PUBLIC_API_URL || "http://localhost:8000").replace(/\/$/, "");
let API_ORIGIN = "http://localhost:8000";
try {
  API_ORIGIN = new URL(API_BASE_URL).origin;
} catch {
  API_ORIGIN = "http://localhost:8000";
}

const runtimeCaching: RuntimeCaching[] = [
  // 1. Backend API and any cross-origin request: strictly NetworkOnly (never cached)
  {
    matcher: ({ url, sameOrigin }) => url.origin === API_ORIGIN || !sameOrigin,
    handler: new NetworkOnly(),
  },
  // 2. Next.js static assets
  {
    matcher: ({ sameOrigin, url }) => sameOrigin && url.pathname.startsWith("/_next/static/"),
    handler: new CacheFirst({
      cacheName: "riego-next-static",
      plugins: [
        new ExpirationPlugin({
          maxEntries: 64,
          maxAgeSeconds: 30 * 24 * 60 * 60,
        }),
      ],
    }),
  },
  // 3. Icons, images, and fonts
  {
    matcher: ({ sameOrigin, url, request }) =>
      sameOrigin &&
      (url.pathname.startsWith("/icons/") ||
        request.destination === "image" ||
        request.destination === "font" ||
        /\.(?:png|jpg|jpeg|svg|gif|webp|ico|woff2?|ttf|otf)$/i.test(url.pathname)),
    handler: new StaleWhileRevalidate({
      cacheName: "riego-static-assets",
      plugins: [
        new ExpirationPlugin({
          maxEntries: 64,
          maxAgeSeconds: 30 * 24 * 60 * 60,
        }),
      ],
    }),
  },
  // 4. Page navigations: NetworkFirst with short timeout
  {
    matcher: ({ sameOrigin, request }) => sameOrigin && request.mode === "navigate",
    handler: new NetworkFirst({
      cacheName: "riego-pages",
      networkTimeoutSeconds: 4,
      plugins: [
        new ExpirationPlugin({
          maxEntries: 32,
          maxAgeSeconds: 7 * 24 * 60 * 60,
        }),
      ],
    }),
  },
];

const serwist = new Serwist({
  precacheEntries: self.__SW_MANIFEST,
  skipWaiting: true,
  clientsClaim: true,
  navigationPreload: true,
  runtimeCaching,
  fallbacks: {
    entries: [
      {
        url: "/~offline",
        matcher({ request }) {
          return request.destination === "document";
        },
      },
    ],
  },
});

serwist.addEventListeners();
