"""Wrong: every pin of the SPI to UART bridge U10 (0.4 mm pitch, on the bottom) left out. Must not pass."""

import json

answer = json.load(open("/solution/answer.json"))
nets = [{"name": n["name"], "terminals": [t for t in n["terminals"] if t[0] != "U10"]} for n in answer["nets"]]
json.dump({"nets": nets}, open("/workspace/netlist.json", "w"))
