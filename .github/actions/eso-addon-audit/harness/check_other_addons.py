import glob
import os
import re
import sys
import tempfile
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env

ROOT = audit_env.projects_root()
ESOUI = audit_env.esoui_dir()
DOCS = audit_env.docs_root()
TARGETS = [name for name in os.environ.get("APH_AUDIT_TARGETS", "").split(",") if name]
OWN = [name for name in os.environ.get("APH_AUDIT_GLOBALS", "").split(",") if name]
COMPATIBLE = [name for name in os.environ.get("APH_AUDIT_COMPATIBLE", "").split(",") if name]

HOOK = re.compile(r"\b(?:ZO_PreHook|ZO_PostHook|SecurePostHook|SecurePreHook|ZO_PreHookHandler|ZO_PostHookHandler)\s*\(\s*([A-Za-z_]\w*)\s*,")
WRITE = re.compile(r"^[ \t]*([A-Z]\w*)(?:\.[A-Za-z_]\w*|\[[^\]\n]+\])+\s*=(?!=)", re.M)
LOOKUP = re.compile(r"_G\s*\[\s*\"([A-Za-z_]\w*)\"\s*\]")
LONG_COMMENT = re.compile(r"--\[(=*)\[.*?\]\1\]", re.S)
LINE_COMMENT = re.compile(r"--[^\n]*")
STRING = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'')
WORD = re.compile(r"[A-Za-z_]\w*")
XML_NAME = re.compile(r'name="([A-Za-z_]\w*)"')
MANIFEST_NAMES = re.compile(r"^## (?:SavedVariables|(?:PC|Console)?(?:Optional)?DependsOn):(.*)$", re.M)
RC_GLOBALS = re.compile(r"globals\s*=\s*\{([^}]*)\}")
ALWAYS_GAME = {"SLASH_COMMANDS", "ESO_Dialogs", "EVENT_MANAGER", "WINDOW_MANAGER", "SCENE_MANAGER", "CALLBACK_MANAGER", "GuiRoot", "_G"}
DEPENDENCY_GLOBALS = {"LibAddonMenu-2.0": "LibAddonMenu2", "IIfA": "IIfA", "InventoryInsight": "IIfA"}
DOCS_NAME = {"PermMemento": "PermanentMemento"}

CACHE = os.path.join(tempfile.gettempdir(), "aph_audit_esoui_names.cache")


def blank_keep_lines(match):
    return re.sub(r"[^\n]", " ", match.group(0))


def strip(text):
    text = LONG_COMMENT.sub(blank_keep_lines, text)
    text = STRING.sub(lambda m: '"' + " " * (len(m.group(0)) - 2) + '"', text)
    return LINE_COMMENT.sub(blank_keep_lines, text)


def game_names():
    source = os.path.join(ESOUI, "esoui")
    stamp = "%s %s" % (source, os.path.getmtime(source) if os.path.isdir(source) else "none")
    if os.path.isfile(CACHE):
        with open(CACHE, encoding="utf-8") as handle:
            if handle.readline().strip() == stamp:
                return set(handle.read().split())
    names = set()
    for path in glob.glob(os.path.join(source, "**", "*.lua"), recursive=True) + glob.glob(os.path.join(source, "**", "*.xml"), recursive=True):
        with open(path, encoding="utf-8", errors="replace") as handle:
            names.update(WORD.findall(handle.read()))
    try:
        with open(CACHE, "w", encoding="utf-8") as handle:
            handle.write(stamp + "\n" + "\n".join(sorted(names)))
    except OSError:
        pass
    return names


def rc_globals(project):
    for folder in (os.path.join(DOCS, DOCS_NAME.get(project, project)), os.path.join(ROOT, project)):
        path = os.path.join(folder, ".eso-auditrc")
        if os.path.isfile(path):
            m = RC_GLOBALS.search(open(path, encoding="utf-8", errors="replace").read())
            if m:
                return re.findall(r'"([^"]+)"', m.group(1))
    return []


def ecosystem_names():
    names = set()
    for folder in sorted(glob.glob(os.path.join(ROOT, "*"))):
        if not os.path.isdir(folder):
            continue
        base = os.path.basename(folder)
        names.update({base, base.replace("-", ""), base.replace("-", "_")})
        names.update(rc_globals(base))
    return names


def locals_in(text):
    found = set()
    for m in re.finditer(r"\blocal[ \t]+(?:function[ \t]+)?([A-Za-z_][\w, \t]*)", text):
        for name in m.group(1).split(","):
            found.add(name.strip().split(" ")[0])
    for m in re.finditer(r"\bfunction\s*[\w.:]*\s*\(([^)]*)\)", text):
        for name in m.group(1).split(","):
            found.add(name.strip())
    for m in re.finditer(r"\bfor\s+([\w,\s]+?)\s+(?:=|in)\b", text):
        for name in m.group(1).split(","):
            found.add(name.strip())
    return found


def project_names(project):
    own = set(OWN) | set(rc_globals(project))
    own.update({project, project.replace("-", ""), project.replace("-", "_")})
    literals, dependencies = set(), set()
    folder = os.path.join(ROOT, project)
    for path in glob.glob(os.path.join(folder, "**", "*.lua"), recursive=True):
        raw = open(path, encoding="utf-8", errors="replace").read()
        raw = LONG_COMMENT.sub(" ", raw)
        raw = LINE_COMMENT.sub(" ", raw)
        raw = LOOKUP.sub(" ", raw)
        for m in STRING.finditer(raw):
            literals.update(WORD.findall(m.group(0)))
    for path in glob.glob(os.path.join(folder, "**", "*.xml"), recursive=True):
        literals.update(XML_NAME.findall(open(path, encoding="utf-8", errors="replace").read()))
    for path in glob.glob(os.path.join(folder, "*.addon")) + glob.glob(os.path.join(folder, "*.txt")):
        for line in MANIFEST_NAMES.findall(open(path, encoding="utf-8", errors="replace").read()):
            for item in line.split():
                name = item.split(">=")[0]
                literals.add(name)
                dependencies.add(DEPENDENCY_GLOBALS.get(name, re.sub(r"\W", "", name)))
    return own, literals, dependencies


def compatible(name):
    for entry in COMPATIBLE:
        if entry.endswith("*"):
            if name.startswith(entry[:-1]):
                return True
        elif name == entry:
            return True
    return False


game, family = None, None
bad, checked = [], 0
for project in TARGETS:
    own, literals, dependencies = project_names(project)
    for path in sorted(glob.glob(os.path.join(ROOT, project, "**", "*.lua"), recursive=True)):
        raw = open(path, encoding="utf-8", errors="replace").read()
        text = strip(raw)
        loc = locals_in(text)
        rel = os.path.relpath(path, ROOT)
        hits = []
        for m in HOOK.finditer(text):
            hits.append((m.start(), m.group(1), "hooks %s" % m.group(1), False))
        for m in WRITE.finditer(text):
            hits.append((m.start(), m.group(1), "writes into %s" % m.group(1), False))
        for m in LOOKUP.finditer(raw):
            hits.append((m.start(), m.group(1), "reaches %s through _G" % m.group(1), True))
        if hits and game is None:
            game = game_names()
            family = ecosystem_names()
        for at, name, what, lookup in hits:
            checked += 1
            if name in loc or name in own or name in game or name in ALWAYS_GAME or name in family or compatible(name):
                continue
            if any(name.startswith(prefix) for prefix in own if len(prefix) >= 4):
                continue
            if lookup and (name in literals or name in dependencies):
                continue
            bad.append("%s:%d  %s, which is not the game's, not this add-on's and not a listed compatibility target" % (rel, raw.count("\n", 0, at) + 1, what))

if bad:
    print("OTHER ADD-ONS CHECK FAILED: an add-on never writes into, hooks or re-anchors another add-on's tables, functions or controls; a documented compatibility target goes in .eso-auditrc compatible_addons")
    for entry in bad:
        print("  " + entry)
    sys.exit(1)
print("OTHER ADD-ONS CHECK OK: %d hooks, writes and _G lookups stay on the game, this add-on or its own family%s" % (checked, (" (compatible: %s)" % ", ".join(COMPATIBLE)) if COMPATIBLE else ""))
