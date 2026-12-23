from pathlib import Path
import re
root = Path(__file__).resolve().parents[1]
source = (root / "src/index.html").read_text(encoding="utf-8")
prefix = source.split("<!-- INCLUDE:", 1)[0]
script = source[source.index("<script>"):]
parts = {}
paths = {}
for rel in re.findall(r"<!-- INCLUDE:(src/[^ ]+\.html) -->", source):
    body = (root / rel).read_text(encoding="utf-8").rstrip("\n")
    ident = re.search(r'<section id="([^"]+)">', body)[1]
    parts[ident] = body
    paths[ident] = rel.removeprefix("src/")
ids = {a: ident for ident, body in parts.items() for a in re.findall(r'\bid="([^"]+)"', body)}
nav = re.sub(r'href="#([^"]+)"', lambda m: 'href="' + paths[m[1]] + '"', prefix)
(root / "revision/index.html").write_text(nav + "</body></html>", encoding="utf-8")
for ident, body in parts.items():
    body = re.sub(r'href="#([^"]+)"', lambda m: 'href="../' + paths[ids[m[1]]] + '#' + m[1] + '"' if m[1] in ids and ids[m[1]] != ident else m[0], body)
    body = re.sub(r'(src|href)="\.\./(assets|src)/', r'\1="../../\2/', body)
    shell = re.sub(r'href="(chapters|appendix)/', r'href="../\1/', nav).replace('href="../assets/style.css"', 'href="../../assets/style.css"')
    target = root / "revision" / paths[ident]
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(shell + '<p><a href="../index.html">전체 목차</a></p>' + body + script, encoding="utf-8")
