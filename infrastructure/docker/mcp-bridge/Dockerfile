FROM node:22-slim@sha256:c88745c2d38bc82ba20d2bdfdb18423b1d2b8968dbcfc6dbae140044ed14b31e

# Install basic utilities potentially needed by tools, plus Debian security fixes
RUN apt-get update && apt-get upgrade -y && apt-get install -y \
    curl \
    git \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy package files
COPY package.json package-lock.json ./

# Configure registry to avoid auth issues
RUN npm config set registry https://registry.npmjs.org/

# Install exactly what package-lock.json pins (including MCP servers from package.json),
# then remove npm, npx, corepack and yarn: the bridge runs without them, and their
# bundled dependencies (cross-spawn, tar) carry known vulnerabilities.
RUN npm ci --no-audit --no-fund && \
    rm -rf /usr/local/lib/node_modules /usr/local/bin/npm /usr/local/bin/npx \
           /usr/local/bin/corepack /usr/local/bin/yarn /usr/local/bin/yarnpkg /opt/yarn-*

# Copy source
COPY . .

# Build TypeScript - Skipped to avoid strict build errors
# RUN npm run build

# Create data directory for filesystem server
RUN mkdir -p /app/data

# Expose port
EXPOSE 8000

# Start server (same as `npm run dev`, without needing npm in the image)
CMD ["node_modules/.bin/ts-node", "src/index.ts"]
