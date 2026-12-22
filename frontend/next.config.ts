import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Build a small self-contained server for the Docker image.
  output: "standalone",
  // Send a page's fixed parts at once and stream in the live parts.
  cacheComponents: true,
  partialPrefetching: true,
  // Do not let `next dev` write AI instruction files into this folder.
  agentRules: false,
  experimental: { agentUpgrade: false },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
