# syntax=docker/dockerfile:1.7
FROM node:24-alpine@sha256:0b019592717d952c939500c73f855a8441f7b6d0b9ad4b4cdcaf086c7de477c4 AS builder
WORKDIR /build
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# Public files can retain their checkout modes when Vite copies them to dist.
RUN npm run build && chmod -R a=rX dist

FROM nginx:stable-alpine@sha256:f0727776f9401cbf050049551a438f4a5343b007220b14c9432af54a0bb9a849
ENV PORTFOLIO_TUNNEL_IP=127.0.0.1 NGINX_ENVSUBST_FILTER=^PORTFOLIO_TUNNEL_IP$
COPY --chmod=0444 nginx.conf /etc/nginx/templates/default.conf.template
COPY --from=builder /build/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=30s --timeout=5s --retries=3 CMD wget -qO /dev/null http://127.0.0.1/ || exit 1
CMD ["nginx", "-g", "daemon off;"]
