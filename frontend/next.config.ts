import type { NextConfig } from "next";

// The browser talks to the API through this same origin, so the session cookie stays first-party.
// A bare "host:port" (what Render's private network gives) is treated as http.
const RAW_BACKEND = process.env.BACKEND_URL ?? "http://localhost:8000";
const BACKEND = /^https?:\/\//.test(RAW_BACKEND) ? RAW_BACKEND : `http://${RAW_BACKEND}`;

const nextConfig: NextConfig = {
  async rewrites() {
    return [{ source: "/api/v1/:path*", destination: `${BACKEND}/api/v1/:path*` }];
  },
  async headers() {
    return [{ source: "/:path*", headers: [
      { key: "X-Frame-Options", value: "DENY" },
      { key: "X-Content-Type-Options", value: "nosniff" },
      { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
    ] }];
  },
};

export default nextConfig;
