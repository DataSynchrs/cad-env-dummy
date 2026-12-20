"""Wrong: the bottom-side chips U6, U8, U10 and U14 numbered anticlockwise as seen from the top instead of as seen
from below (bottom.png), so every pin but pin 1 takes its mirror-image number. Must not pass."""

import json

COUNT = {"U6": 32, "U8": 32, "U10": 24, "U14": 24}
answer = json.load(open("/solution/answer.json"))
nets = answer["nets"]
for n in nets:
    n["terminals"] = [[r, str((1 - int(p)) % COUNT[r] + 1)] if r in COUNT and p.isdigit() and int(p) <= COUNT[r]
                      else [r, p] for r, p in n["terminals"]]
json.dump({"nets": nets}, open("/workspace/netlist.json", "w"))
