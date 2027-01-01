import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  allowedDevOrigins: ["127.0.0.1"],
  output: "standalone",
  async headers() {
    return [{ source: "/sw.js", headers: [
      { key: "Content-Type", value: "application/javascript; charset=utf-8" },
      { key: "Cache-Control", value: "no-cache, no-store, must-revalidate" },
      { key: "Content-Security-Policy", value: "default-src 'self'; script-src 'self'" },
      { key: "X-Content-Type-Options", value: "nosniff" }
    ] }];
  },
  reactStrictMode: true,
  typescript: {
    tsconfigPath: "./tsconfig.json"
  }
};

export default nextConfig;
