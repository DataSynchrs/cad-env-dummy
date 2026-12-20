# Task-author tool image for board-netlist: KiCad from the Ubuntu archive (pinned) plus the Python libraries
# prepare.py uses. Not used at run time by the agent or the verifier.
FROM ubuntu:26.10@sha256:29ac5e68db830ab61b7d77c1ffdb78c73f0631de88a5d77bf4399868f64f38dd
ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        kicad=10.0.6+dfsg-1 python3-shapely=2.1.2-1ubuntu2 python3-pil=12.3.0-1ubuntu2.1 \
        python3-numpy=1:2.4.6+ds-4ubuntu1 python3-scipy=1.17.1-5ubuntu1 fonts-dejavu-core \
    && rm -rf /var/lib/apt/lists/*
