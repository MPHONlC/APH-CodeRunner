import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env

ITEM_TEXT = re.compile(r'SetTooltipText\(\s*ItemTooltip\s*,')
FIXED_BOX = re.compile(r'\b(?!\w*[Mm]easure)(?:\w*[Tt]ip|\w*[Tt]ooltip\w*|[Tt]ip_\w+):SetDimensions\(\s*[A-Z][A-Z0-9_]*\s*,')
ROOT = audit_env.projects_root()
item_text, fixed_box = [], []
scanned = 0
for project in sorted(os.listdir(ROOT)):
    if audit_env.only_targets() and project not in audit_env.targets():
        continue
    for folder, dirs, names in os.walk(os.path.join(ROOT, project)):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in names:
            if not name.endswith(".lua"):
                continue
            path = os.path.join(folder, name)
            scanned += 1
            for number, line in enumerate(open(path, encoding="utf-8", errors="replace"), 1):
                if ITEM_TEXT.search(line):
                    item_text.append("%s:%d  %s" % (path, number, line.strip()))
                if FIXED_BOX.search(line):
                    fixed_box.append("%s:%d  %s" % (path, number, line.strip()))

if item_text:
    print("TOOLTIP FIT CHECK FAILED: plain text in ItemTooltip draws a box as wide as an item card; use InformationTooltip, which fits its text:")
    for entry in item_text:
        print("  " + entry)
if fixed_box:
    print("TOOLTIP FIT CHECK FAILED: these tooltip boxes take a constant width, so short text sits in a long box; measure with GetTextDimensions() and size to that:")
    for entry in fixed_box:
        print("  " + entry)
if item_text or fixed_box:
    sys.exit(1)
print("TOOLTIP FIT CHECK OK: %d Lua files, no plain text in ItemTooltip and no tooltip box with a constant width" % scanned)
