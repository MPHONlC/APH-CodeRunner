import glob, os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env

PLATFORM_LINE = re.compile(r"^(console|pc)[/\\](.+\.(?:lua|xml))\s*$", re.I | re.M)
GAMEPAD_UI = re.compile(r"\b(?:ZO_\w+_Gamepad|ADDON_MANAGER_GAMEPAD|MAIN_MENU_GAMEPAD|GAMEPAD_[A-Z_]+|IsInGamepadPreferredMode|CreateGamepad\w+|SYSTEMS)\b")
DEFINED = re.compile(r"^\s*function\s+([A-Za-z_][\w.]*)[.:](\w+)\s*\(|^\s*([A-Za-z_][\w.]*)\.(\w+)\s*=\s*function\b", re.M)
MODE_PICKS_PLATFORM = re.compile(r"(?:IsInGamepadPreferredMode\(\)|is_gamepad\w*\(\))\s+and\s+\w*[Cc]onsole\w*\s+or\b")
GUARD = re.compile(r"IsConsoleUI\(\)|call_optional|CallOptional")
ROOT = audit_env.projects_root()
HARNESS = os.path.join(audit_env.workspace_root(), "#Backups", "Harness")
bad = []
platform_files = 0


def lua_files(project):
    for folder, dirs, names in os.walk(os.path.join(ROOT, project)):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in names:
            if name.endswith(".lua"):
                yield os.path.join(folder, name)


def manifest_text(project):
    for ext in (".addon", ".txt"):
        path = os.path.join(ROOT, project, project + ext)
        if os.path.isfile(path):
            return open(path, encoding="utf-8", errors="replace").read()
    return ""


for project in sorted(os.listdir(ROOT)):
    if audit_env.only_targets() and project not in audit_env.targets():
        continue
    if not os.path.isdir(os.path.join(ROOT, project)):
        continue
    listed = {}
    for folder, rest in PLATFORM_LINE.findall(manifest_text(project)):
        path = os.path.join(ROOT, project, folder, rest.strip().replace("\\", "/"))
        if path.endswith(".lua") and os.path.isfile(path):
            listed[os.path.normpath(path)] = folder.lower()
    names = {}
    for path, folder in listed.items():
        platform_files += 1
        text = open(path, encoding="utf-8", errors="replace").read()
        if folder == "console":
            for index, line in enumerate(text.split("\n")):
                match = GAMEPAD_UI.search(line.split("--", 1)[0])
                if match:
                    bad.append("%s:%d  %s is gamepad UI, which PC has too, but the game never loads a Console folder on PC; move this file to a neutral folder" % (path, index + 1, match.group(0)))
        for owner, member, owner2, member2 in DEFINED.findall(text):
            names[((owner or owner2), (member or member2))] = (path, folder)
    for path in lua_files(project):
        if os.path.normpath(path) in listed:
            continue
        lines = open(path, encoding="utf-8", errors="replace").read().split("\n")
        for index, line in enumerate(lines):
            code = line.split("--", 1)[0]
            if MODE_PICKS_PLATFORM.search(code):
                bad.append("%s:%d  picks a platform module from the input mode; PC gamepad would get the console table, which is empty on PC. Use IsConsoleUI()" % (path, index + 1))
            for (owner, member), (where, folder) in names.items():
                if not re.search(r"\b" + re.escape(owner) + r"[.:]" + re.escape(member) + r"\b", code):
                    continue
                window = "\n".join(lines[max(0, index - 2):index + 1])
                if GUARD.search(window) or re.search(r"\bif\s+" + re.escape(owner) + r"\." + re.escape(member) + r"\b", window) or re.search(re.escape(owner) + r"\." + re.escape(member) + r"\s+and\b", window) or re.search(r"\band\s+" + re.escape(owner) + r"\." + re.escape(member) + r"\b", window):
                    continue
                bad.append("%s:%d  reads %s.%s, defined only in %s, which the game loads on %s only" % (path, index + 1, owner, member, os.path.relpath(where, ROOT), folder))
    if listed and os.path.isdir(HARNESS):
        marker = project + ".addon"
        for harness in sorted(glob.glob(os.path.join(HARNESS, "harness_*.lua"))):
            text = open(harness, encoding="utf-8", errors="replace").read()
            if marker in text and "SkippedByGameLoader" not in text:
                bad.append("%s loads %s without the game's folder rule, so it tests files the game would skip" % (harness, marker))

if bad:
    print("PLATFORM FOLDER CHECK FAILED: the game's add-on loader picks files by folder name. Console/ loads only on console and PC/ only on PC, whatever the input mode.")
    for entry in bad:
        print("  " + entry)
    sys.exit(1)
print("PLATFORM FOLDER CHECK OK: nothing outside %d platform-only files depends on them, and no gamepad UI sits in a Console folder" % platform_files)
