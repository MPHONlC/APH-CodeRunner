import fnmatch, glob, os, re, shutil, sys

src, dest, extras = sys.argv[1], sys.argv[2], sys.argv[3:]
name = os.path.basename(os.path.normpath(dest))
manifest = next((f"{name}{ext}" for ext in (".addon", ".txt") if os.path.isfile(os.path.join(src, f"{name}{ext}"))), None)
if not manifest:
    sys.exit(f"No manifest {name}.addon or {name}.txt in {src}")

keep = {manifest}
missing = []
for line in open(os.path.join(src, manifest), encoding="utf-8-sig"):
    line = line.strip()
    if not line or line.startswith(("#", ";")):
        continue
    pattern = re.sub(r"\$\([^)]*\)", "*", line.replace("\\", "/"))
    found = glob.glob(os.path.join(src, pattern))
    if not found:
        missing.append(line)
    keep.update(os.path.relpath(f, src) for f in found)
if missing:
    sys.exit("Manifest lists files that are not here: " + ", ".join(missing))

for extra in ("BuildHash.lua", "CHANGELOG.md", "LICENSE.md"):
    if os.path.isfile(os.path.join(src, extra)):
        keep.add(extra)

for extra in extras:
    base = os.path.join(src, extra)
    if not os.path.exists(base):
        sys.exit(f"Extra path {extra} is not here")
    for root, dirs, files in os.walk(base) if os.path.isdir(base) else [(src, [], [extra])]:
        for f in files:
            keep.add(os.path.relpath(os.path.join(root, f), src))

ignored = []
ignore_file = os.path.join(src, ".build-ignore")
if os.path.isfile(ignore_file):
    ignored = [l.strip().rstrip("/") for l in open(ignore_file) if l.strip() and not l.startswith("#")]

def is_ignored(rel):
    parts = rel.split("/")
    return any(fnmatch.fnmatch(part, pat) for pat in ignored for part in parts)

for root, dirs, files in os.walk(src):
    dirs[:] = [d for d in dirs if not d.startswith(".")]
    for f in files:
        rel = os.path.relpath(os.path.join(root, f), src)
        if f.lower().endswith((".dds", ".slug", ".ttf", ".otf")) and not is_ignored(rel):
            keep.add(rel)

for rel in sorted(keep):
    out = os.path.join(dest, rel)
    os.makedirs(os.path.dirname(out), exist_ok=True)
    shutil.copy2(os.path.join(src, rel), out)
    print(rel)
