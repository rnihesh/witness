import type { NextConfig } from 'next';

const api = process.env.WITNESS_API_URL ?? 'http://localhost:8080';

export default {
  output: 'standalone',
  poweredByHeader: false,
  // The browser polls a live run through this site, so the API needs no CORS.
  rewrites: async () => [
    { source: '/api/runs/:token', destination: `${api}/api/runs/:token` },
    { source: '/api/support', destination: `${api}/api/support` },
  ],
} satisfies NextConfig;
