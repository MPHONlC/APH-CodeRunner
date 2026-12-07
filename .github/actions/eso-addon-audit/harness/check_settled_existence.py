import glob
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env
import lua_text

ROOT = audit_env.projects_root()
GLOBAL_NAMES = {"LibAddonMenu-2.0": "LibAddonMenu2"}
DEPENDS = re.compile(r"^## DependsOn:(.*)$", re.M)
OPTIONAL = re.compile(r"^## OptionalDependsOn:(.*)$", re.M)
DOC_FUNCTION = re.compile(r"^\* ([A-Z]\w*)\(", re.M)
ALWAYS = {"SCENE_MANAGER", "CALLBACK_MANAGER", "EVENT_MANAGER", "WINDOW_MANAGER", "ANIMATION_MANAGER"}
TYPE_CHECK = re.compile(r"\btype\(\s*([A-Za-z_]\w*)((?:\.\w+)*)\s*\)\s*[~=]=\s*\"(?:function|table)\"")
BARE_CHECK = re.compile(r"\b(?:if|and|or|not|elseif)\s+(?:not\s+)?([A-Z]\w*)\s+(?:then|and|or)\b")


def manifest_of(folder, project):
    for ext in (".addon", ".txt"):
        path = os.path.join(folder, project + ext)
        if os.path.isfile(path):
            return open(path, encoding="utf-8", errors="replace").read()
    return ""


def names(pattern, text):
    found = set()
    for line in pattern.findall(text):
        for item in line.split():
            name = item.split(">=")[0]
            found.add(GLOBAL_NAMES.get(name, name))
    return found


def own_globals(files):
    found = set()
    for path in files:
        raw = open(path, encoding="utf-8", errors="replace").read()
        code = lua_text.code_only(raw)
        for match in re.finditer(r"^([A-Za-z_]\w*)\s*=\s*\1\s+or\s*\{", code, re.M):
            found.add(match.group(1))
        for match in re.finditer(r"_G\[\"([A-Za-z_]\w*)\"\]\s*=", raw):
            found.add(match.group(1))
    return found


def defined_fields(files, owners):
    found = set()
    for path in files:
        code = lua_text.code_only(open(path, encoding="utf-8", errors="replace").read())
        for owner in owners:
            for match in re.finditer(r"\bfunction\s+%s[.:](\w+)\s*\(" % re.escape(owner), code):
                found.add((owner, match.group(1)))
            for match in re.finditer(r"(?<![\w.])%s\.(\w+)\s*=\s*function\b" % re.escape(owner), code):
                found.add((owner, match.group(1)))
    return found


def engine_functions():
    path = audit_env.docs_file()
    if not os.path.isfile(path):
        return set()
    return set(DOC_FUNCTION.findall(open(path, encoding="utf-8", errors="replace").read()))


def main():
    engine = engine_functions()
    projects = audit_env.targets() if audit_env.only_targets() else sorted(
        name for name in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, name)))
    library_fields = {}
    for project in projects:
        folder = os.path.join(ROOT, project)
        files = [path for path in glob.glob(os.path.join(folder, "**", "*.lua"), recursive=True)
                 if "/libs/" not in path.lower()]
        owners = own_globals(files)
        library_fields[project] = (owners, defined_fields(files, owners))
    by_global = {}
    for project, (owners, fields) in library_fields.items():
        for owner in owners:
            by_global.setdefault(owner, set()).update(field for who, field in fields if who == owner)
    bad, checked = [], 0
    for project in projects:
        folder = os.path.join(ROOT, project)
        manifest = manifest_of(folder, project)
        if not manifest:
            continue
        required = names(DEPENDS, manifest)
        optional = names(OPTIONAL, manifest)
        owners, _ = library_fields[project]
        settled = required | owners
        for path in sorted(glob.glob(os.path.join(folder, "**", "*.lua"), recursive=True)):
            if "/libs/" in path.lower():
                continue
            checked += 1
            rel = os.path.relpath(path, ROOT)
            raw = open(path, encoding="utf-8", errors="replace").read()
            code = lua_text.code_only(raw)
            found = lua_text.blocks(code)
            lines = raw.split("\n")
            for match in TYPE_CHECK.finditer(raw):
                if code[match.start():match.start() + 4] != "type":
                    continue
                base, tail = match.group(1), match.group(2)
                field = tail[1:].split(".")[0] if tail else ""
                reason = None
                if base in settled and field and field in by_global.get(base, set()):
                    reason = "%s.%s always exists (%s)" % (base, field, "own library" if base in owners else "DependsOn")
                elif base in ALWAYS and field:
                    reason = "%s is a game object every UI has; call the method" % base
                elif base in engine and not tail:
                    reason = "%s is an engine function in ESOUIDocumentation.txt" % base
                elif base in optional and field and lua_text.enclosing_function(code, match.start(), found):
                    reason = "optional library %s checked on every call; set a flag once at load" % base
                if reason:
                    number = lua_text.line_of(code, match.start())
                    bad.append("%s:%d  %s  [%s]" % (rel, number, lines[number - 1].strip()[:120], reason))
            for match in BARE_CHECK.finditer(code):
                name = match.group(1)
                if name in engine:
                    number = lua_text.line_of(code, match.start())
                    bad.append("%s:%d  %s  [%s is an engine function in ESOUIDocumentation.txt]" % (rel, number, lines[number - 1].strip()[:120], name))
    if bad:
        print("SETTLED EXISTENCE CHECK FAILED: existence checks on names that always exist, or optional libraries re-checked per call (ExoY, ESOUI 2026-12-07: check once at load, keep a flag)")
        for entry in bad:
            print("  " + entry)
        return 1
    print("SETTLED EXISTENCE CHECK OK: no settled existence checks in %d Lua files" % checked)
    return 0


if __name__ == "__main__":
    sys.exit(main())
