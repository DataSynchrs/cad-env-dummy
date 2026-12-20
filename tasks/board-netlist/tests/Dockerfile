# Verifier image: plain Python and the grader with its answer key. The agent never sees this folder.
FROM ubuntu:26.10@sha256:29ac5e68db830ab61b7d77c1ffdb78c73f0631de88a5d77bf4399868f64f38dd
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8
RUN apt-get update && apt-get install -y --no-install-recommends python3 && rm -rf /var/lib/apt/lists/*
COPY . /tests/
RUN mkdir -p /workspace /logs/verifier
WORKDIR /workspace
