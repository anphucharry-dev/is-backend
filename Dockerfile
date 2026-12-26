# The online copy (deploy/README.md). Running on your own PC does not use this file.
FROM node:22-slim AS pages
WORKDIR /src/frontend
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci
COPY frontend/ ./
# the type check also reads the demo data used by frontend tests (src/constants/categoryThumbnails.test.ts)
COPY docs/demo-data/demo_catalog.json docs/demo-data/product_photos.json /src/docs/demo-data/
ENV VITE_API_URL=/api
RUN npm run build

FROM python:3.13-slim
RUN apt-get update && apt-get install -y --no-install-recommends tesseract-ocr tesseract-ocr-vie fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
WORKDIR /srv
ENV PYTHONUNBUFFERED=1 PYTHONUTF8=1
COPY deploy/requirements.txt deploy/
RUN pip install --no-cache-dir -r deploy/requirements.txt
COPY app/ app/
COPY db/ db/
COPY scripts/ scripts/
COPY deploy/ deploy/
COPY docs/schema.sql docs/schema.sql
COPY docs/demo-data/ docs/demo-data/
COPY frontend/public/ frontend/public/
COPY --from=pages /src/frontend/dist frontend/dist
CMD ["python", "-m", "deploy.start"]
