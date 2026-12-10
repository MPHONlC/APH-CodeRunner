import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env

KEY_DOWN = re.compile(r"(?<![\w.:\"'])IsKeyDown\s*\(")
ANY_READ = re.compile(r"\bDIRECTIONAL_INPUT\s*:\s*Get(?:X|Y|XY)\s*\(([^)]*)\)")
CONTROLLER = re.compile(r"\bZO_MovementController\s*:\s*New\s*\(")
ROOT = audit_env.projects_root()


def call_arguments(text, start):
    depth, index, commas = 1, start, 0
    while index < len(text) and depth > 0:
        char = text[index]
        if char in "({[":
            depth += 1
        elif char in ")}]":
            depth -= 1
        elif char == "," and depth == 1:
            commas += 1
        index += 1
    return commas + 1


bad = []
checked = 0
for project in sorted(os.listdir(ROOT)):
    if audit_env.only_targets() and project not in audit_env.targets():
        continue
    for folder, dirs, names in os.walk(os.path.join(ROOT, project)):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in names:
            if not name.endswith(".lua"):
                continue
            path = os.path.join(folder, name)
            checked += 1
            text = open(path, encoding="utf-8", errors="replace").read()
            code = "\n".join(line.split("--", 1)[0] for line in text.split("\n"))
            for match in KEY_DOWN.finditer(code):
                bad.append("%s:%d  IsKeyDown is private; listen for a key event or keybind instead" % (path, code.count("\n", 0, match.start()) + 1))
            for match in ANY_READ.finditer(code):
                wanted = match.group(1)
                if not wanted.strip() or "ZO_DI_DPAD" in wanted:
                    bad.append("%s:%d  this DIRECTIONAL_INPUT read includes the D-pad, whose branch calls the private IsKeyDown; name a stick or use UI_SHORTCUT_INPUT_UP/DOWN keybinds" % (path, code.count("\n", 0, match.start()) + 1))
            for match in CONTROLLER.finditer(code):
                if call_arguments(code, match.end()) < 3:
                    bad.append("%s:%d  ZO_MovementController with no magnitude function reads the D-pad through the private IsKeyDown; use UI_SHORTCUT_INPUT_UP/DOWN keybinds" % (path, code.count("\n", 0, match.start()) + 1))

if bad:
    print("PRIVATE INPUT CHECK FAILED: the D-pad read in DIRECTIONAL_INPUT calls the private IsKeyDown. From an add-on frame that error stops the shared loop, and the game's own menus lose up and down until a reload.")
    for entry in bad:
        print("  " + entry)
    sys.exit(1)
print("PRIVATE INPUT CHECK OK: no add-on input read reaches IsKeyDown in %d Lua files" % checked)
