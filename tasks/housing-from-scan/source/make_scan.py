"""Make the scan of AH-30-L (runs in FreeCAD via cad-run; called by make_task.py).

The left-hand solid from housing.py is tessellated with a chordal deviation of at most DEFLECTION, each mesh
vertex is then moved by a random vector of length up to NOISE (the same move for every triangle that shares the
vertex, so the mesh stays closed), and the whole mesh is put in an arbitrary pose. Written as binary STL to
/out/AH-30-L_scan.stl; the pose to /out/scan_pose.json (for the task author only). Fixed seed: the scan is
reproducible.
"""

import json
import math
import os
import random
import struct
import sys

import MeshPart

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import housing  # noqa: E402

DEFLECTION, ANGULAR, NOISE, SEED = 0.02, 0.15, 0.02, 3017
rng = random.Random(SEED)

solid = housing.build(housing.SPEC)
mesh = MeshPart.meshFromShape(Shape=solid, LinearDeflection=DEFLECTION, AngularDeflection=ANGULAR, Relative=False)
points, facets = mesh.Topology


def unit():
    while True:
        v = [rng.uniform(-1, 1) for _ in range(3)]
        n = math.sqrt(sum(c * c for c in v))
        if 0.1 < n <= 1:
            return [c / n for c in v]


# Arbitrary pose: a rotation about a random axis by a random angle, then a translation.
axis = unit()
ang = rng.uniform(0.4, 2.8)
c, s = math.cos(ang), math.sin(ang)
x, y, z = axis
R = [[c + x * x * (1 - c), x * y * (1 - c) - z * s, x * z * (1 - c) + y * s],
     [y * x * (1 - c) + z * s, c + y * y * (1 - c), y * z * (1 - c) - x * s],
     [z * x * (1 - c) - y * s, z * y * (1 - c) + x * s, c + z * z * (1 - c)]]
T = [rng.uniform(-150, 150) for _ in range(3)]

moved = []
for p in points:
    d = unit()
    m = rng.uniform(0, NOISE)
    q = [p.x + d[0] * m, p.y + d[1] * m, p.z + d[2] * m]
    moved.append([sum(R[i][j] * q[j] for j in range(3)) + T[i] for i in range(3)])

with open("/out/AH-30-L_scan.stl", "wb") as fh:
    fh.write(b"scan of a machined part; units mm".ljust(80, b" "))
    fh.write(struct.pack("<I", len(facets)))
    for a, b, cc in facets:
        pa, pb, pc = moved[a], moved[b], moved[cc]
        u = [pb[i] - pa[i] for i in range(3)]
        v = [pc[i] - pa[i] for i in range(3)]
        n = [u[1] * v[2] - u[2] * v[1], u[2] * v[0] - u[0] * v[2], u[0] * v[1] - u[1] * v[0]]
        ln = math.sqrt(sum(t * t for t in n)) or 1.0
        fh.write(struct.pack("<12fH", *[t / ln for t in n], *pa, *pb, *pc, 0))
json.dump({"rotation": R, "translation": T, "deflection": DEFLECTION, "noise": NOISE, "facets": len(facets)},
          open("/out/scan_pose.json", "w"), indent=1)
print("scan:", len(points), "vertices,", len(facets), "facets")
