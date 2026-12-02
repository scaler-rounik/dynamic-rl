FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends poppler-utils && rm -rf /var/lib/apt/lists/* \
 && pip install --no-cache-dir openpyxl pandas pdfplumber python-docx xlrd
WORKDIR /app
COPY workspace /app/workspace
RUN mkdir -p /app/workspace/deliverables
