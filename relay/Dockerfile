FROM node:18-alpine

WORKDIR /app

# Copy package files
COPY package.json ./

# Install dependencies
RUN npm install --production

# Copy application files
COPY relay-client.js ./

# Set environment variables (will be overridden by docker-compose)
ENV NODE_ENV=production
ENV RELAY_INSTANCE_ID=
ENV API_BASE_URL=http://web:8000
ENV API_TOKEN=
ENV DB_HOST=mariadb
ENV DB_PORT=3306
ENV DB_USER=root
ENV DB_PASSWORD=
ENV DB_NAME=anime_tool

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=40s --retries=3 \
  CMD node -e "require('http').request({path: '/health', port: 3000}, (r) => {process.exit(r.statusCode === 200 ? 0 : 1)}).end()" || exit 1

# Run the application
CMD ["node", "relay-client.js"]
