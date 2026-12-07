import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env

ESOUI = os.path.join(audit_env.latest_esoui(audit_env.workspace_root()), "esoui")
if not os.path.isdir(ESOUI):
    ESOUI = audit_env.latest_esoui(audit_env.workspace_root())
DEFINED = set()
for folder, _, names in os.walk(ESOUI):
    for name in names:
        if name.endswith(".xml"):
            text = open(os.path.join(folder, name), encoding="utf-8", errors="replace").read()
            DEFINED.update(re.findall(r'<Font name="(ZoFont\w+)"', text))
if not DEFINED:
    print("FONT NAMES CHECK SKIPPED: no esoui source found to read the game's font list from")
    sys.exit(0)

USE = re.compile(r'"(ZoFont\w+)"(?!\s*\.\.)')
FILE = re.compile(r'EsoUI/Common/Fonts/[\w\-]+\.(?:slug|otf|ttf)', re.I)
NOT_SLUG_PATH = re.compile(r'"[\w\- /$().]*/[\w\-]+\.(?:otf|ttf)[|"]', re.I)
ROOT = audit_env.projects_root()
bad, files, not_slug = [], [], []
for project in sorted(os.listdir(ROOT)):
    if audit_env.only_targets() and project not in audit_env.targets():
        continue
    for folder, dirs, names in os.walk(os.path.join(ROOT, project)):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in names:
            path = os.path.join(folder, name)
            if name.lower().endswith((".otf", ".ttf")):
                not_slug.append(path)
                continue
            if not name.endswith((".lua", ".xml")):
                continue
            for number, line in enumerate(open(path, encoding="utf-8", errors="replace"), 1):
                for font in USE.findall(line):
                    if font not in DEFINED:
                        bad.append("%s:%d  %s" % (path, number, font))
                for font in FILE.findall(line):
                    files.append("%s:%d  %s" % (path, number, font))
                for font in NOT_SLUG_PATH.findall(line):
                    not_slug.append("%s:%d  %s" % (path, number, font))

if not_slug:
    print("FONT NAMES CHECK FAILED: the game only draws .slug fonts, so an .otf or .ttf falls back to the default font with no error; convert it with slugfont.exe from the game's client folder and point at the .slug")
    for entry in not_slug:
        print("  " + entry)
if files:
    print("FONT NAMES CHECK FAILED: these set a font file directly, which skips the game's backup fonts, so Cyrillic and Japanese text shows as boxes; use the face instead, such as \"$(BOLD_FONT)|14|soft-shadow-thin\" on PC or \"$(GAMEPAD_MEDIUM_FONT)|14|soft-shadow-thick\" on console")
    for entry in files:
        print("  " + entry)
if bad:
    print("FONT NAMES CHECK FAILED: these fonts do not exist in the game, so SetFont falls back to a default; use a real ZoFont name or a font string such as \"$(BOLD_FONT)|11|soft-shadow-thin\"")
    for entry in bad:
        print("  " + entry)
if bad or files or not_slug:
    sys.exit(1)
print("FONT NAMES CHECK OK: every ZoFont name used exists in the game (%d defined), and no project ships or points at an .otf or .ttf" % len(DEFINED))
