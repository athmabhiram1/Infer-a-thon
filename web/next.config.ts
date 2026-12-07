import type { NextConfig } from "next";

// Server-side only: where the browser's same-origin /api/gate/* calls are proxied.
// Never exposed to client code.
const API_URL = (process.env.BATONGATE_API_URL ?? "http://localhost:8000").replace(/\/+$/, "");

const nextConfig: NextConfig = {
  // Parallel agents/dev servers can use their own build dir: NEXT_DIST_DIR=.next-cockpit
  distDir: process.env.NEXT_DIST_DIR ?? ".next",
  reactStrictMode: true,
  poweredByHeader: false,
  // /gate can take 10s+ while SIE models answer; keep the dev/start proxy from cutting it off.
  experimental: { proxyTimeout: 120_000 },
  async rewrites() {
    return [{ source: "/api/gate/:path*", destination: `${API_URL}/:path*` }];
  },
};

export default nextConfig;
