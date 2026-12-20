# Agent image: Python image tools and this task's inputs only. Builds on its own from this folder.
FROM ubuntu:26.10@sha256:29ac5e68db830ab61b7d77c1ffdb78c73f0631de88a5d77bf4399868f64f38dd

ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 LC_ALL=C.UTF-8

# Image analysis in Python at exact versions (numpy, Pillow, SciPy, OpenCV, scikit-image), plus curl, Node.js and
# procps for installed coding agents.
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates python3 curl procps nodejs npm \
        python3-numpy=1:2.4.6+ds-4ubuntu1 python3-pil=12.3.0-1ubuntu2.1 python3-scipy=1.17.1-5ubuntu1 \
        python3-opencv=4.10.0+dfsg-9ubuntu1 python3-skimage=0.26.0-3build1 \
    && rm -rf /var/lib/apt/lists/*

RUN useradd --create-home --uid 10001 --shell /bin/bash cad && mkdir -p /workspace/input && chown -R cad:cad /workspace
COPY --chown=cad:cad views/ /workspace/input/views/
COPY --chown=cad:cad board-notes.md /workspace/input/board-notes.md
USER cad
WORKDIR /workspace
