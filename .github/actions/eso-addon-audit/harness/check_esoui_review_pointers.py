import fnmatch
import glob
import html
import os
import re
import sys
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env
import lua_text

ROOT = audit_env.projects_root()
DOCS = audit_env.docs_root()
ALLOWED = {".txt", ".addon", ".lua", ".xml", ".dds", ".slug", ".font", ".md", ".pdf"}
DOC_STEMS = {"readme", "license", "licence", "unlicense", "copying", "copyright", "changelog", "changes", "notice", "authors", "credits"}
OPTIONAL = re.compile(r"^##\s*((?:PC|Console)?OptionalDependsOn)\s*:(.*)$", re.M)
REQUIRED = re.compile(r"^##\s*((?:PC|Console)?DependsOn)\s*:(.*)$", re.M)
NO_FILTERS = {"EVENT_ADD_ON_LOADED", "EVENT_PLAYER_ACTIVATED", "EVENT_PLAYER_DEACTIVATED"}
ADD_FILTER = re.compile(r"AddFilterForEvent\s*\(\s*[^,()]+,\s*(EVENT_\w+)")
CHAR_ID = re.compile(r"NewCharacterIdSettings\s*\(")
HANDLER = re.compile(r"<(On\w+)\b[^>]*>(.*?)</\1\s*>", re.S)
ASSIGN = re.compile(r"(?<![\w.:\]~<>=])([A-Za-z_]\w*)\s*=(?!=)")
LOCALS = re.compile(r"\blocal\s+(?:function\s+)?([A-Za-z_][\w\s,]*)")
PARAMS = re.compile(r"\bfunction\s*[\w.:]*\s*\(([^)]*)\)")
FOR_VARS = re.compile(r"\bfor\s+([\w\s,]+?)\s+(?:=|in)\b")
INCLUDE = re.compile(r"<(?:Script|Include)\b[^>]*\bfile\s*=\s*\"([^\"]+)\"")


def ignore_patterns(project):
    for path in (os.path.join(DOCS, project, ".build-ignore"), os.path.join(ROOT, project, ".build-ignore")):
        if os.path.isfile(path):
            lines = open(path, encoding="utf-8", errors="replace").read().splitlines()
            return [".*", "__*"] + [line.strip() for line in lines if line.strip() and not line.strip().startswith("#")]
    return [".*", "__*"]


def ignored(rel, patterns):
    parts = rel.split("/")
    for pattern in patterns:
        anchored = pattern.startswith("/")
        pattern = pattern.strip("/")
        if anchored or "/" in pattern:
            if fnmatch.fnmatch(rel, pattern) or rel.startswith(pattern + "/"):
                return True
        elif any(fnmatch.fnmatch(part, pattern) for part in parts):
            return True
    return False


def shipped(folder, patterns):
    out = []
    for root, dirs, names in os.walk(folder):
        rel_root = os.path.relpath(root, folder).replace(os.sep, "/")
        rel_root = "" if rel_root == "." else rel_root + "/"
        dirs[:] = sorted(d for d in dirs if not ignored(rel_root + d, patterns))
        for name in sorted(names):
            rel = rel_root + name
            if not ignored(rel, patterns):
                out.append(rel)
    return out


def resolve(entry, files):
    entry = entry.strip().replace("\\", "/").lstrip("/")
    if "$(" in entry:
        pattern = re.sub(r"\$\([^)]*\)", "*", entry).lower()
        return [f for f in files if fnmatch.fnmatch(f.lower(), pattern) and f.count("/") == entry.count("/")]
    return [f for f in files if f.lower() == entry.lower()]


def handler_leaks(body):
    code = lua_text.code_only(html.unescape(body))
    known = {"self"}
    for group in LOCALS.findall(code) + PARAMS.findall(code) + FOR_VARS.findall(code):
        known.update(name.strip() for name in group.replace("function", " ").split(",") if name.strip())
    leaks = []
    for m in ASSIGN.finditer(code):
        name = m.group(1)
        before = code[:m.start()].rstrip()
        if name in known or name in ("local", "function") or before.endswith("local") or before.endswith(","):
            continue
        leaks.append((name, code[:m.start()].count("\n")))
    return leaks


bad, checked = [], 0
for project in audit_env.targets():
    folder = os.path.join(ROOT, project)
    manifests = [project + ext for ext in (".addon", ".txt") if os.path.isfile(os.path.join(folder, project + ext))]
    if not manifests:
        continue
    checked += 1
    if len(manifests) > 1:
        bad.append("%s: both %s and %s exist; the game reads one of them, keep the one you maintain" % (project, manifests[0], manifests[1]))
    patterns = ignore_patterns(project)
    files = shipped(folder, patterns)
    loaded = set()
    for manifest in manifests:
        text = open(os.path.join(folder, manifest), encoding="utf-8", errors="replace").read().lstrip("\ufeff")
        for number, line in enumerate(text.split("\n"), 1):
            size = len(line.rstrip("\r").encode("utf-8"))
            if size > 301:
                bad.append("%s/%s:%d: the line is %d bytes; ESOUI allows 301, so split it into two rows with the same tag" % (project, manifest, number, size))
            stripped = line.strip()
            if stripped and not stripped.startswith(("#", ";")):
                loaded.update(resolve(stripped, files))
        for key, value in OPTIONAL.findall(text):
            for entry in value.split():
                if ">=" in entry:
                    bad.append("%s/%s: ## %s %s has a >= version, which OptionalDependsOn does not support" % (project, manifest, key, entry))
        for key, value in REQUIRED.findall(text) + OPTIONAL.findall(text):
            for entry in value.split():
                version = entry.split(">=", 1)[1] if ">=" in entry else ""
                if len(version) > 1 and version.startswith("0"):
                    bad.append("%s/%s: ## %s %s has a leading zero; write the plain number" % (project, manifest, key, entry))
    for rel in [f for f in files if f.lower().endswith(".xml")]:
        source = open(os.path.join(folder, rel), encoding="utf-8", errors="replace").read()
        base = rel.rsplit("/", 1)[0] + "/" if "/" in rel else ""
        for entry in INCLUDE.findall(source):
            loaded.update(resolve(entry, files) or resolve(base + entry.lstrip("/"), files))
    for rel in files:
        stem, ext = os.path.splitext(os.path.basename(rel))
        full = "%s/%s" % (project, rel)
        if ext.lower() not in ALLOWED and stem.lower() not in DOC_STEMS:
            bad.append("%s: %s file type is not on ESOUI's list (.txt .addon .lua .xml .dds .slug .font .md .pdf); add it to .build-ignore or remove it" % (full, ext or "a file without an extension"))
        if rel.split("/")[0] == "EditorSupport":
            continue
        if ext.lower() in (".lua", ".xml") and rel not in loaded:
            bad.append("%s: no manifest line or XML Script/Include loads it, so it ships as dead code; remove it or load it" % full)
        if ext.lower() == ".lua":
            source = open(os.path.join(folder, rel), encoding="utf-8", errors="replace").read()
            code = lua_text.code_only(source)
            for m in ADD_FILTER.finditer(code):
                if m.group(1) in NO_FILTERS:
                    bad.append("%s:%d: AddFilterForEvent on %s, which takes no filters" % (full, code[:m.start()].count("\n") + 1, m.group(1)))
            for m in CHAR_ID.finditer(code):
                depth, end = 0, m.end() - 1
                while end < len(code):
                    depth += {"(": 1, ")": -1}.get(code[end], 0)
                    if depth == 0:
                        break
                    end += 1
                if "GetWorldName" in code[m.end():end]:
                    bad.append("%s:%d: NewCharacterIdSettings gets GetWorldName(); character IDs are unique per server already" % (full, code[:m.start()].count("\n") + 1))
        if ext.lower() == ".xml":
            path = os.path.join(folder, rel)
            source = open(path, encoding="utf-8", errors="replace").read()
            comment_lines = set()
            for m in re.finditer(r"<!--(.*?)-->", source, re.S):
                if "--" in m.group(1) or m.group(1).endswith("-"):
                    first = source[:m.start()].count("\n") + 1
                    comment_lines.update(range(first, first + m.group(0).count("\n") + 1))
                    bad.append("%s:%d: a comment holds -- ; XML forbids it, so validators and editors reject the file" % (full, first))
            try:
                ET.fromstring(source.lstrip("\ufeff").encode("utf-8"))
            except ET.ParseError as error:
                if error.position[0] not in comment_lines:
                    bad.append("%s:%d: not well-formed XML (%s)" % (full, error.position[0], str(error).split(":")[0]))
            for m in HANDLER.finditer(source):
                for name, offset in handler_leaks(m.group(2)):
                    bad.append("%s:%d: <%s> assigns global %s; keep it local or put it on the add-on table" % (full, source[:m.start(2)].count("\n") + 1 + offset, m.group(1), name))

if bad:
    print("ESOUI REVIEW POINTERS CHECK FAILED: points ESOUI reviewers flag in uploads (forums t=10790) are not all followed")
    for entry in bad:
        print("  " + entry)
    sys.exit(1)
print("ESOUI REVIEW POINTERS CHECK OK: %d add-ons keep manifest lines within 301 bytes, use >= only in required dependencies with plain numbers, have one manifest, ship only ESOUI file types with no dead Lua or XML, filter only filterable events, keep GetWorldName out of character-ID saves, and ship well-formed XML with no globals in handlers" % checked)
