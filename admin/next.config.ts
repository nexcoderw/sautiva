import type { NextConfig } from "next";

const localAdminOrigin = "http://admin.localhost:4000";

const nextConfig: NextConfig = {
  logging: { serverFunctions: false },
  cacheComponents: true,
  partialPrefetching: true,
  poweredByHeader: false,
  experimental: {
    optimizePackageImports: ["@hugeicons/core-free-icons"],
  },
  async redirects() {
    const configuredOrigin = process.env.SAUTIVA_ADMIN_ORIGIN?.replace(
      /\/$/u,
      "",
    );
    if (
      process.env.NODE_ENV !== "development" ||
      (configuredOrigin && configuredOrigin !== localAdminOrigin)
    ) {
      return [];
    }

    // Keep the admin session on its own hostname in local development.
    return ["/", "/login"].map((source) => ({
      source,
      has: [{ type: "header", key: "host", value: "localhost:4000" }],
      destination: `${localAdminOrigin}/login`,
      permanent: false,
    }));
  },
  async headers() {
    return [
      {
        source: "/:path*",
        headers: [
          {
            key: "Content-Security-Policy",
            value:
              "frame-ancestors 'none'; object-src 'none'; base-uri 'self'; form-action 'self'",
          },
          { key: "Referrer-Policy", value: "no-referrer" },
          { key: "X-Content-Type-Options", value: "nosniff" },
        ],
      },
    ];
  },
};

export default nextConfig;
