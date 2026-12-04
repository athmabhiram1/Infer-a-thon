// STUB — fixer lane owns the final next.config.*. Minimal stand-in so
// `npm run build` is green before the merge. Replace freely on merge.
/** @type {import('next').NextConfig} */
const nextConfig = {
  reactStrictMode: true,
  // Silence multi-lockfile workspace inference (a stray lockfile exists
  // above the repo on this machine); scoped to this stub app directory.
  outputFileTracingRoot: __dirname,
};

module.exports = nextConfig;
