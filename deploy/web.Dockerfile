# The Witness website. Built on the dev machine (scripts/deploy) and copied in, so the server never runs next build.
FROM node:26-trixie-slim
WORKDIR /app
COPY apps/web/.next/standalone ./
COPY apps/web/.next/static ./apps/web/.next/static
ENV NODE_ENV=production HOSTNAME=0.0.0.0 PORT=3000
USER node
EXPOSE 3000
CMD ["node", "apps/web/server.js"]
