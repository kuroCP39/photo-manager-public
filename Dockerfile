
FROM node:22-bookworm-slim

RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ffmpeg \
        python3 \
        make \
        g++ \
    && rm -rf /var/lib/apt/lists/*

ARG APP_UID=1000
ARG APP_GID=1003

WORKDIR /app

COPY package*.json ./

RUN npm ci --omit=dev

# アプリ本体は書き換え不要なのでroot所有のまま配置
COPY . .

# データディレクトリを作成
RUN mkdir -p /app/data \
    && chown "$APP_UID:$APP_GID" /app/data

USER ${APP_UID}:${APP_GID}

ENV NODE_ENV=production
ENV PORT=3000
ENV MEDIA_DIR=/data/Memory
ENV DATABASE_PATH=/app/data/photo-manager.db

EXPOSE 3000

CMD ["node", "server.js"]
