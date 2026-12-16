import type { NextConfig } from "next";
const api = process.env.API_INTERNAL_URL || "http://127.0.0.1:8000";
const vton = process.env.VTON_INTERNAL_URL || "http://127.0.0.1:8765";
const config: NextConfig = {
  devIndicators: false,
  output: "standalone",
  images: {
    remotePatterns: [
      {
        protocol: "https",
        hostname: "images.unsplash.com",
        pathname: "/**",
      },
    ],
  },
  async rewrites() {
    return [
      { source: "/api/:path*", destination: `${api}/api/:path*` },
      { source: "/media/:path*", destination: `${api}/media/:path*` },
      { source: "/vton/:path*", destination: `${vton}/:path*` },
    ];
  },
};
export default config;
