# Agent image: the CAD tools and this task's inputs only. Builds on its own from this folder.
FROM ubuntu:26.10@sha256:29ac5e68db830ab61b7d77c1ffdb78c73f0631de88a5d77bf4399868f64f38dd

ENV DEBIAN_FRONTEND=noninteractive LANG=C.UTF-8 LC_ALL=C.UTF-8 QT_QPA_PLATFORM=offscreen

# CAD tools at exact versions: FreeCAD 1.1.3 (headless), the Gmsh mesher, the CalculiX FE solver, ezdxf.
# General tools: poppler (PDF to text and PNG), curl, Node.js and procps (used by installed coding agents).
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
        ca-certificates python3 poppler-utils curl procps nodejs npm \
        freecad=1.1.3+dfsg-3build1 gmsh=4.15.2+ds1-1 calculix-ccx=2.21-1build1 python3-ezdxf=1.4.3-1 \
    && rm -rf /var/lib/apt/lists/*

COPY --chmod=755 cad-run /usr/local/bin/cad-run
COPY cad_run.py /opt/cad/cad_run.py
RUN useradd --create-home --uid 10001 --shell /bin/bash cad && mkdir -p /workspace && chown cad:cad /workspace
COPY --chown=cad:cad input/ /workspace/input/
USER cad
WORKDIR /workspace
