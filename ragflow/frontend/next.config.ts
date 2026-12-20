import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // Lets the dev server work when opened as http://127.0.0.1:3000, not only as
  // localhost. Without it the page renders but never becomes interactive.
  allowedDevOrigins: ["127.0.0.1"],
  // Build from this folder even if a stray lockfile exists higher up (for example D:\package-lock.json).
  cacheComponents: true,
  partialPrefetching: true,
  turbopack: {
    root: process.cwd(),
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
