# source: Node plus all libraries and the code. Used by `make lint`
FROM node:24-alpine AS source
ENV NEXT_TELEMETRY_DISABLED=1
WORKDIR /srv
COPY package.json package-lock.json ./
RUN npm ci
COPY . .

FROM source AS build
RUN npm run build

# runtime: only the built site, as a user without admin rights
FROM node:24-alpine AS runtime
ENV NODE_ENV=production NEXT_TELEMETRY_DISABLED=1 HOSTNAME=0.0.0.0 PORT=3000
WORKDIR /srv
COPY --from=build /srv/.next/standalone ./
COPY --from=build /srv/.next/static ./.next/static
USER node
EXPOSE 3000
CMD ["node", "server.js"]
