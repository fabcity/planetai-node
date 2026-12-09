FROM debian:bookworm-slim
RUN apt-get update \
 && apt-get install -y --no-install-recommends chromium fonts-dejavu-core python3 python3-websockets ca-certificates \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /printer
COPY print.py .
CMD ["python3", "-u", "print.py"]
