import type { NextConfig } from "next";

// static export: the site is plain files served by nginx, live data comes from the API websocket
const config: NextConfig = {
  output: "export",
  reactStrictMode: true,
  images: { unoptimized: true },
  agentRules: false,
  experimental: { agentUpgrade: false },
};

export default config;
