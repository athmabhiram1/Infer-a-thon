# BatonGate web (Next.js) — production image using standalone output.
# Build ARG/ENV carry only the non-secret API origin used by the server-side
# /api/gate/* proxy (next.config.ts rewrites). Secrets (SIE_API_KEY,
# GITHUB_TOKEN, approver token) are NEVER baked in — they arrive at runtime.

FROM node:22-bookworm-slim AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci

FROM node:22-bookworm-slim AS builder
WORKDIR /app
COPY --from=deps /app/node_modules ./node_modules
COPY . .
# Non-secret build-time origin for the server-side proxy. Compose passes
# http://api:8000; local docker builds default to the same.
ARG BATONGATE_API_URL=http://api:8000
ENV BATONGATE_API_URL=$BATONGATE_API_URL
RUN npm run build

FROM node:22-bookworm-slim AS runner
WORKDIR /app
ENV NODE_ENV=production PORT=3000 HOSTNAME=0.0.0.0
COPY --from=builder /app/.next/standalone ./
COPY --from=builder /app/.next/static ./.next/static
# web/ has no public/ directory, so there is nothing to COPY — and COPY would
# fail the build if the source is missing. Create an empty one for server.js
# instead (re-add a COPY if public/ assets are ever added).
RUN mkdir -p ./public && chown -R 1001:1001 /app
USER 1001
EXPOSE 3000
CMD ["node", "server.js"]
