FROM node:22-alpine AS build
WORKDIR /app
# Ограничиваем память Node: на маленьком сервере сборка не уходит в своп.
ENV NODE_OPTIONS=--max-old-space-size=512
COPY package.json package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY . .
# Проверка типов (tsc) идёт до слияния; в образе только сборка Vite — секунды и мало памяти.
RUN npx vite build

FROM nginx:1.27-alpine
COPY nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=build /app/dist /usr/share/nginx/html
