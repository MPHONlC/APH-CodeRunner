import glob
import os
import re
import subprocess
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env

PROJECTS = audit_env.projects_root()
DOCS = audit_env.docs_file()
SOURCE = os.path.join(audit_env.esoui_dir(), "esoui")
CONSTANT = re.compile(r"^[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+$")
TOKEN = re.compile(r"\b[A-Z][A-Z0-9]*(?:_[A-Z0-9]+)+\b")
GLOBAL_OP = re.compile(r"\b(GETGLOBAL|SETGLOBAL)\s+\d+\s+-?\d+\s+; (\S+)")
LINE = re.compile(r"^\s*\d+\s+\[(\d+)\]")
STRING_ID = re.compile(r"\"(SI_[A-Z0-9_]+)\"")
STRING_KEY = re.compile(r"^\s*\[?\"?(SI_[A-Z0-9_]+)\"?\]?\s*=", re.M)
STRING_PREFIX = re.compile(r"\"(SI_[A-Z0-9_]*_)\"\s*\.\.")
TABLE_KEY = re.compile(r"^\s*([A-Z][A-Z0-9_]*)\s*=[^=]", re.M)
XML_NAME = re.compile(r"\bname=\"([A-Z][A-Z0-9_]*)\"")
LONG_BRACKET = re.compile(r"\[(=*)\[.*?\]\1\]", re.S)


def without_comments(text):
    out, i, n = [], 0, len(text)
    while i < n:
        if text.startswith("--", i):
            m = LONG_BRACKET.match(text, i + 2)
            i = m.end() if m else (text.find("\n", i) if text.find("\n", i) >= 0 else n)
            continue
        c = text[i]
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
            continue
        out.append(c)
        i += 1
    return "".join(out)


def documented():
    names, section = set(), ""
    with open(DOCS, encoding="utf-8", errors="replace") as handle:
        for line in handle:
            stripped = line.strip()
            if stripped.startswith("h2. "):
                section = stripped[4:]
            elif section in ("Global Variables", "Events"):
                match = re.match(r"\* ([A-Z][A-Z0-9_]*)\b", stripped)
                if match:
                    names.add(match.group(1))
    return names


def in_source():
    names = set()
    for root, _dirs, files in os.walk(SOURCE):
        for name in files:
            if name.endswith((".lua", ".xml")):
                text = open(os.path.join(root, name), encoding="utf-8", errors="replace").read()
                names |= set(TOKEN.findall(without_comments(text) if name.endswith(".lua") else text))
    return names


def listing(path):
    done = subprocess.run(["luac5.1", "-l", "-p", path], capture_output=True, text=True)
    return done.stdout if done.returncode == 0 else ""


def own_names():
    names = set()
    for path in glob.glob(os.path.join(PROJECTS, "*", "**", "*"), recursive=True):
        if path.endswith(".lua"):
            text = open(path, encoding="utf-8", errors="replace").read()
            names |= set(STRING_ID.findall(text)) | set(STRING_KEY.findall(text))
            keys = set(TABLE_KEY.findall(text))
            for prefix in STRING_PREFIX.findall(text):
                names |= {prefix + key for key in keys}
            names |= {name for op, name in GLOBAL_OP.findall(listing(path)) if op == "SETGLOBAL"}
        elif path.endswith(".xml"):
            names |= set(XML_NAME.findall(open(path, encoding="utf-8", errors="replace").read()))
        elif path.endswith((".txt", ".addon")):
            for line in re.findall(r"^##\s*SavedVariables\w*:(.*)$", open(path, encoding="utf-8", errors="replace").read(), re.M):
                names |= set(line.split())
    return names


def main():
    if not os.path.isfile(DOCS) or not os.path.isdir(SOURCE):
        print("API CONSTANT CHECK FAILED: the ESO documentation or UI source is missing under %s" % audit_env.esoui_dir())
        return 1
    known = documented() | in_source() | own_names() | set(audit_env.other_addon_globals())
    missing = {}
    for project in audit_env.targets():
        for path in sorted(glob.glob(os.path.join(PROJECTS, project, "**", "*.lua"), recursive=True)):
            for raw in listing(path).splitlines():
                match = GLOBAL_OP.search(raw)
                if not match or match.group(1) != "GETGLOBAL" or not CONSTANT.match(match.group(2)) or match.group(2) in known:
                    continue
                line = LINE.match(raw)
                missing.setdefault(match.group(2), set()).add("%s:%s" % (os.path.relpath(path, PROJECTS), line.group(1) if line else "?"))
    version = audit_env.docs_api_version(DOCS)
    if missing:
        print("API CONSTANT CHECK FAILED: these constants are in neither the %s documentation nor the game's UI source, so they read as nil in game (another add-on's global goes in other_addon_globals in .eso-auditrc)" % version)
        for name in sorted(missing):
            print("  %s  <- %s" % (name, ", ".join(sorted(missing[name]))))
        return 1
    print("API CONSTANT CHECK OK: every constant the add-ons read exists in the %s documentation, the game's UI source or the add-ons themselves" % version)
    return 0


if __name__ == "__main__":
    sys.exit(main())
