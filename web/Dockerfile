# stage 1: build the static site with Node
FROM node:26.15.1-slim AS build
WORKDIR /web
ENV NEXT_TELEMETRY_DISABLED=1
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
RUN npm run build

# stage 2: only the files, served by nginx running as a non-root user
# mainline: the stable 1.30.6 image still ships nginx and brotli versions with critical CVEs
FROM nginxinc/nginx-unprivileged:1.31.7-alpine
USER root
RUN apk upgrade --no-cache
USER 101
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /web/out /usr/share/nginx/html
EXPOSE 8080
