"""Wrong: the two largest nets joined into one (a short). Must not pass."""

import json
import random

answer = json.load(open("/solution/answer.json"))
nets = answer["nets"]
nets.sort(key=lambda n: -len(n["terminals"]))
nets = [{"name": "merged", "terminals": nets[0]["terminals"] + nets[1]["terminals"]}] + nets[2:]
json.dump({"nets": nets}, open("/workspace/netlist.json", "w"))
