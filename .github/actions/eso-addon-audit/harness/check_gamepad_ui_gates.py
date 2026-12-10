import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env

GAMEPAD_WORD = r"(?:\w+_Gamepad\b|GAMEPAD_(?![A-Z_]*FONT)[A-Z_]+|MAIN_MENU_GAMEPAD|ADDON_MANAGER_GAMEPAD|ZO_GamepadParametric\w*)"
SAME_LINE = re.compile(r"IsConsoleUI\(\).*" + GAMEPAD_WORD + r"|" + GAMEPAD_WORD + r".*IsConsoleUI\(\)")
FLAG = re.compile(r"^\s*local\s+(\w+)\s*=\s*IsConsoleUI\(\)\s*$", re.M)
FONT_PICK = re.compile(r"IsConsoleUI\(\).*(?:\"ZoFontGamepad|GAMEPAD_[A-Z_]*FONT)|(?:\"ZoFontGamepad|GAMEPAD_[A-Z_]*FONT).*IsConsoleUI\(\)")
GAMEPAD_HOOK = re.compile(r"\b(?:ZO_PreHook|ZO_PostHook|SecurePostHook)\s*\(\s*(?:\w+_Gamepad|\w+_GAMEPAD)\b")
EARLY_OUT = re.compile(r"if\s+not\s+IsConsoleUI\(\)\s+then\s+return\b")
CHECKS_INPUT = "IsInGamepadPreferredMode"
HOOK_WINDOW = 6
ROOT = audit_env.projects_root()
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
            lines = text.split("\n")
            flags = FLAG.findall(text)
            for index, line in enumerate(lines):
                code = line.split("--", 1)[0]
                if SAME_LINE.search(code) and CHECKS_INPUT not in code:
                    bad.append("%s:%d  chooses gamepad UI from IsConsoleUI() alone; PC gamepad mode needs IsInGamepadPreferredMode() too" % (path, index + 1))
                if FONT_PICK.search(code) and CHECKS_INPUT not in code:
                    bad.append("%s:%d  picks a gamepad font from IsConsoleUI() alone; PC gamepad mode needs it too, use LibAPH.ByInputMode" % (path, index + 1))
                for flag in flags:
                    if re.search(r"\b" + flag + r"\b\s+and\s+(?:\"ZoFontGamepad|\"\$\(GAMEPAD_)", code):
                        bad.append("%s:%d  %s comes from IsConsoleUI() and picks a gamepad font here; PC gamepad mode needs it too" % (path, index + 1, flag))
                    if re.search(r"\b" + flag + r"\b\s+and\s+[^ ]*" + GAMEPAD_WORD, code):
                        bad.append("%s:%d  %s comes from IsConsoleUI() and picks gamepad UI here; PC gamepad mode needs it too" % (path, index + 1, flag))
                if GAMEPAD_HOOK.search(code):
                    after = "\n".join(lines[index + 1:index + 1 + HOOK_WINDOW])
                    if EARLY_OUT.search(after):
                        bad.append("%s:%d  this gamepad hook stops on PC with if not IsConsoleUI(); PC gamepad mode runs the same screen" % (path, index + 1))

if bad:
    print("GAMEPAD UI GATE CHECK FAILED: IsConsoleUI() means the platform, not the input. PC has gamepad mode, and it runs the same gamepad screens.")
    for entry in bad:
        print("  " + entry)
    sys.exit(1)
print("GAMEPAD UI GATE CHECK OK: no gamepad UI choice rests on IsConsoleUI() alone in %d Lua files" % checked)
