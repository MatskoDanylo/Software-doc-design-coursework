# Stage 1: build the SPA
# Same Node/npm as the one that wrote package-lock.json (Node 24.11.1, npm 11.6.2):
# newer npm rejects this lock file in `npm ci` because of optional wasm32 packages.
FROM node:24.11.1-slim AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# Empty value: the SPA calls /api on its own origin, nginx proxies it to the backend.
ARG VITE_API_URL=
ENV VITE_API_URL=${VITE_API_URL}
RUN npm run build

# Stage 2: serve static files and proxy the API
FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80
HEALTHCHECK --interval=10s --timeout=3s --retries=3 CMD wget -q -O /dev/null http://127.0.0.1/ || exit 1
