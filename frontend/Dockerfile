# Build: docker build -t sanad-frontend ./frontend
FROM node:20-alpine AS build
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci
COPY . .
ARG VITE_API_BASE_URL=/api
ENV VITE_API_BASE_URL=$VITE_API_BASE_URL
RUN npm run build

FROM nginx:alpine
COPY --from=build /app/dist /usr/share/nginx/html
# The official nginx entrypoint renders this template with the runtime
# SANAD_API_KEY. The key is injected server-side and never enters the JS bundle.
COPY nginx.conf /etc/nginx/templates/default.conf.template
EXPOSE 80
