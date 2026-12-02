FROM ubuntu:24.04

RUN apt-get update && apt-get install -y --no-install-recommends \
    build-essential \
    libfuse3-dev \
    fuse3 \
    pkg-config \
    ca-certificates \
    curl \
    jq \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app
COPY Makefile ./
COPY src ./src
COPY tests ./tests
RUN make && chmod +x tests/test_hauntedfs.sh

RUN mkdir -p /haunted/lower /haunted/upper /haunted/mnt
ENV HAUNTED_BRAIN_HOST=brain
ENV HAUNTED_BRAIN_PORT=1337

CMD ["./hauntedfs", "/haunted/lower", "/haunted/upper", "/haunted/mnt", "-f", "-o", "allow_other"]
