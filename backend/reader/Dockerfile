FROM debian:bookworm-slim
RUN apt-get update && apt-get install -y --no-install-recommends python3 python3-pil libreoffice-writer libreoffice-impress poppler-utils tesseract-ocr tesseract-ocr-eng tesseract-ocr-hin fonts-dejavu-core fonts-liberation fonts-noto-core && rm -rf /var/lib/apt/lists/*
ENV HOME=/tmp LANG=C.UTF-8 OMP_THREAD_LIMIT=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /tmp
USER 65534:65534
ENTRYPOINT ["python3","-I","-B","-c"]
