"""Check whether an existing version's libraries are complete."""

import json
import os
from pathlib import Path

from launcher.core.game import iter_library_artifacts

mc = Path(os.environ["APPDATA"]) / ".minecraft"
version = "26.3"
data = json.loads((mc / "versions" / version / f"{version}.json").read_text("utf-8"))

missing = []
for kind, _lib, artifact in iter_library_artifacts(data):
    path = mc / "libraries" / artifact["path"]
    if not path.exists():
        missing.append(str(path))

print("version:", version)
print("jar exists:", (mc / "versions" / version / f"{version}.jar").exists())
print("missing libraries:", len(missing))
for item in missing[:10]:
    print("  ", item)
