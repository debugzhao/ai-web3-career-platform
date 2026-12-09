import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  poweredByHeader: false,
  // `postgres` is only used on the server; never bundle it.
  serverExternalPackages: ["postgres"],
};

export default nextConfig;
