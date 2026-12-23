from pathlib import Path
import re
root = Path(__file__).resolve().parents[1]
source = (root / "src/index.html").read_text(encoding="utf-8")
output = re.sub(r"<!-- INCLUDE:(src/[^ ]+\.html) -->", lambda m: (root / m[1]).read_text(encoding="utf-8").rstrip("\n"), source)
assert "<!-- INCLUDE:" not in output
for path in ("draft/manuscript.html", "revision/index.html"):
    target = root / path
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(output, encoding="utf-8")
