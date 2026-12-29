FROM node:22-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
RUN npm run build

FROM nginx:1.29-alpine
RUN apk add --no-cache openssl
COPY nginx.conf /etc/nginx/templates/default.conf.template
# --chmod: il permesso di esecuzione si perde se i file passano da Windows.
COPY --chmod=755 certificato.sh /docker-entrypoint.d/10-certificato.sh
COPY --from=build /app/dist /usr/share/nginx/html
EXPOSE 80 443
