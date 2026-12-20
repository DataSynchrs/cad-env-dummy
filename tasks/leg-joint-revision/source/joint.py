"""The knee joint KJ-100 (task author's tool, never given to the agent): the one place its sizes live.

Shaft axis = Z, Z = 0 on the housing's back face, the cover on the +Z side (the canonical frame). ``parts(rev)``
returns every part instance of revision "A" or "B" (the reference answer) as FreeCAD solids in the assembled
position in that frame, keyed by role. make_inputs.py gives the agent the Rev A parts under neutral names, each at
its own arbitrary pose.
Bearings are library models: one solid ring d x D x B with a 45-degree chamfer r_s on each of its four edges.
"""

import math

BEARINGS = {   # d, D, B, r_s, d_a min, D_a max  (standards/bearings.txt)
    "6001": (12.0, 28.0, 8.0, 0.3, 14.0, 26.0),
    "6201": (12.0, 32.0, 10.0, 0.6, 16.0, 28.0),
    "6002": (15.0, 32.0, 9.0, 0.3, 17.0, 30.0),
    "6301": (12.0, 37.0, 12.0, 1.0, 17.0, 32.0),
}
# ISO 286 deviations in mm: (over, up to and including): (lower, upper)   (standards/fits.txt)
FITS = {
    "H7": {(10, 18): (0.0, 0.018), (18, 30): (0.0, 0.021), (30, 50): (0.0, 0.025)},
    "g6": {(10, 18): (-0.017, -0.006), (18, 30): (-0.020, -0.007), (30, 50): (-0.025, -0.009)},
    "k5": {(10, 18): (0.001, 0.009), (18, 30): (0.002, 0.011), (30, 50): (0.002, 0.013)},
    "F7": {(10, 18): (0.016, 0.034), (18, 30): (0.020, 0.041), (30, 50): (0.025, 0.050)},
}
OLD, NEW = "6001", "6201"
HOUSING = {"half": 28.0, "corner_r": 4.0, "z1": 32.0, "seat_z": 4.0, "mount_at": 20.0, "mount_d": 4.5,
           "tap_pcd": 40.0, "tap_d": 2.5, "tap_depth": 8.0, "tap_start": 45.0}
SHAFT = {"flange_d": 30.0, "flange_z": (-8.0, -3.0), "journal_end": 32.0, "groove_d": 11.5, "groove_w": 1.1}
COVER = {"d": 48.0, "t": 5.0, "spigot_h": 2.0, "bore": 22.0, "hole_d": 3.4}
CIRCLIP = {"id": 11.5, "od": 17.0, "t": 1.0}
SCREW = {"head_d": 5.5, "head_h": 3.0, "shank_d": 2.5, "length": 8.0}
PLAY = 0.1   # inner stack axial play, between the inner spacer and bearing B


def mid(size, fit):
    for (lo, hi), (a, b) in FITS[fit].items():
        if lo < size <= hi:
            return size + (a + b) / 2
    raise ValueError((size, fit))


def layout(rev):
    """All sizes and positions of one revision."""
    d, D, B, r, da, Da = BEARINGS[OLD if rev == "A" else NEW]
    z_seat, z_face = HOUSING["seat_z"], HOUSING["z1"] - COVER["spigot_h"]
    stack = z_face - z_seat
    return {
        "bearing": (d, D, B, r), "bearing_a_z": z_seat, "bearing_b_z": z_face - B,
        "housing_bore": mid(D, "H7"), "housing_land": Da,
        "shaft_shoulder": da, "journal": mid(d, "k5"),
        "outer_spacer": {"od": mid(D, "g6"), "id": Da, "z0": z_seat + B, "len": stack - 2 * B},
        "inner_spacer": {"od": da, "bore": mid(d, "F7"), "z0": z_seat + B, "len": stack - 2 * B - PLAY},
        "cover_spigot": mid(D, "g6"), "circlip_z": z_face,
    }


def bearing_solid(d, D, B, r):
    import FreeCAD as App
    import Part
    V = App.Vector
    pts = [(d / 2 + r, 0), (D / 2 - r, 0), (D / 2, r), (D / 2, B - r), (D / 2 - r, B), (d / 2 + r, B), (d / 2, B - r),
           (d / 2, r), (d / 2 + r, 0)]
    face = Part.Face(Part.makePolygon([V(x, 0, z) for x, z in pts]))
    return face.revolve(V(0, 0, 0), V(0, 0, 1), 360).Solids[0]


def parts(rev):
    import FreeCAD as App
    import Part
    V = App.Vector
    L = layout(rev)
    h = HOUSING

    def cyl(dd, z0, z1, x=0.0, y=0.0):
        return Part.makeCylinder(dd / 2, z1 - z0, V(x, y, z0))

    def tube(od, idd, z0, z1):
        return cyl(od, z0, z1).cut(cyl(idd, z0 - 1, z1 + 1))

    out = {}
    block = Part.makeBox(2 * h["half"], 2 * h["half"], h["z1"], V(-h["half"], -h["half"], 0))
    block = block.makeFillet(h["corner_r"], [e for e in block.Edges if abs(e.Vertexes[0].Point.z - e.Vertexes[-1].Point.z) > 1])
    tools = [cyl(L["housing_bore"], h["seat_z"], h["z1"] + 1), cyl(L["housing_land"], -1, h["seat_z"] + 0.5)]
    for sx in (-1, 1):
        for sy in (-1, 1):
            tools.append(cyl(h["mount_d"], -1, h["z1"] + 1, sx * h["mount_at"], sy * h["mount_at"]))
    taps = [(h["tap_pcd"] / 2 * math.cos(math.radians(h["tap_start"] + 90 * k)),
             h["tap_pcd"] / 2 * math.sin(math.radians(h["tap_start"] + 90 * k))) for k in range(4)]
    for x, y in taps:
        tools.append(cyl(h["tap_d"], h["z1"] - h["tap_depth"], h["z1"] + 1, x, y))
    out["housing"] = block.cut(tools[0].multiFuse(tools[1:])).removeSplitter()

    s = SHAFT
    shaft = cyl(s["flange_d"], *s["flange_z"]).fuse(cyl(L["shaft_shoulder"], s["flange_z"][1] - 0.5, h["seat_z"]))
    shaft = shaft.fuse(cyl(L["journal"], h["seat_z"] - 0.5, s["journal_end"]))
    z_c = L["circlip_z"]
    groove = tube(L["journal"] + 2, s["groove_d"], z_c, z_c + s["groove_w"])
    out["shaft"] = shaft.cut(groove).removeSplitter()

    b = bearing_solid(*L["bearing"])
    out["bearing_a"] = b.translated(V(0, 0, L["bearing_a_z"]))
    out["bearing_b"] = b.translated(V(0, 0, L["bearing_b_z"]))
    o, i = L["outer_spacer"], L["inner_spacer"]
    out["outer_spacer"] = tube(o["od"], o["id"], o["z0"], o["z0"] + o["len"])
    out["inner_spacer"] = tube(i["od"], i["bore"], i["z0"], i["z0"] + i["len"])

    c = COVER
    zc0 = h["z1"] - c["spigot_h"]
    cover = cyl(c["d"], h["z1"], h["z1"] + c["t"]).fuse(cyl(L["cover_spigot"], zc0, h["z1"] + 0.5))
    ctools = [cyl(c["bore"], zc0 - 1, h["z1"] + c["t"] + 1)] + [cyl(c["hole_d"], h["z1"] - 1, h["z1"] + c["t"] + 1, x, y) for x, y in taps]
    out["cover"] = cover.cut(ctools[0].multiFuse(ctools[1:])).removeSplitter()
    cl = CIRCLIP
    out["circlip"] = tube(cl["od"], cl["id"], z_c, z_c + cl["t"])
    sc = SCREW
    zt = h["z1"] + c["t"]
    for k, (x, y) in enumerate(taps, 1):
        out[f"screw_{k}"] = cyl(sc["head_d"], zt, zt + sc["head_h"], x, y).fuse(cyl(sc["shank_d"], zt - sc["length"], zt + 0.5, x, y)).removeSplitter()
    for name, shape in out.items():
        assert shape.isValid() and len(shape.Solids) == 1, name
        out[name] = shape.Solids[0]
    return out


def library_bearing(name=NEW):
    d, D, B, r = BEARINGS[name][:4]
    return bearing_solid(d, D, B, r)
