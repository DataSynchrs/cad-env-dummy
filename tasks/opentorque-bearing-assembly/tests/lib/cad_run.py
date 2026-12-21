"""Run the FreeCAD script named by CAD_SCRIPT inside freecadcmd, with plain output and a real exit code.

freecadcmd buffers Python output in its own console and exits 0 even when the script raises. Here the
script's stdout and stderr go straight to the process's file descriptors, an uncaught exception prints its
traceback and exits 1, and sys.exit(n) exits n.
"""

import os
import runpy
import sys
import traceback

sys.stdout = open(1, "w", buffering=1, encoding="utf-8", errors="replace", closefd=False)
sys.stderr = open(2, "w", buffering=1, encoding="utf-8", errors="replace", closefd=False)
script = os.environ.get("CAD_SCRIPT", "")
code = 0
try:
    sys.path.insert(0, os.path.dirname(os.path.abspath(script)))
    for extra in filter(None, os.environ.get("CAD_PYTHONPATH", "").split(":")):
        sys.path.insert(0, extra)
    sys.argv = [script, *filter(None, os.environ.get("CAD_ARGS", "").split("\x1f"))]
    runpy.run_path(script, run_name="__main__")
except SystemExit as exc:
    code = exc.code if isinstance(exc.code, int) else (0 if exc.code is None else 1)
except BaseException:
    traceback.print_exc()
    code = 1
sys.stdout.flush()
sys.stderr.flush()
os._exit(code)
