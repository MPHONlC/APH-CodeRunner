import json, os, re, subprocess, sys, tempfile, zipfile
import xml.etree.ElementTree as ET
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env

ROOT = audit_env.projects_root()
WORKBOOK = os.path.join(audit_env.docs_root(), "APH-User-Text-Inventory.xlsx")
ACCEPTED = os.path.join(audit_env.docs_root(), "APH-User-Text-Inventory.accepted.json")
NS = {"m": "http://schemas.openxmlformats.org/spreadsheetml/2006/main"}
REL = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}id"
SKIP_TABS = ("How to use", "Overview")

CAPTURE = r'''
local found = {}
local texts = {}
local next_id = 100000
local stub
stub = setmetatable({}, { __index = function() return stub end, __call = function() return stub end })
local env = {}
env.ZO_CreateStringId = function(id, text)
	next_id = next_id + 1
	env[id] = next_id
	found[#found + 1] = id
	texts[id] = tostring(text)
end
env.SafeAddString = function(id, text)
	for name, value in pairs(env) do
		if value == id and type(name) == "string" then
			found[#found + 1] = name
			texts[name] = tostring(text)
			return
		end
	end
end
env.SafeAddVersion = function() end
env._G = env
env.GetCVar = function() return "en" end
env.string, env.table, env.pairs, env.ipairs, env.type, env.tostring, env.next, env.select, env.math = string, table, pairs, ipairs, type, tostring, next, select, math
setmetatable(env, { __index = function(_, key) if type(key) == "string" and key:match("^SI_") then return nil end return stub end })
local chunk = assert(loadfile(arg[1]))
setfenv(chunk, env)
local ok, err = pcall(chunk)
if not ok then io.stderr:write(tostring(err) .. "\n") os.exit(2) end
for _, id in ipairs(found) do
	local text = (texts[id] or ""):gsub("\\", "\\\\"):gsub("\n", "\\n")
	io.write(id, "\t", text, "\n")
end
'''


def manifest(project):
    for ext in (".addon", ".txt"):
        path = os.path.join(ROOT, project, project + ext)
        if os.path.isfile(path):
            return path
    return None


def title_of(path):
    for line in open(path, encoding="utf-8", errors="replace"):
        if line.startswith("## Title:"):
            return re.sub(r"\|c[0-9A-Fa-f]{6}|\|r", "", line[len("## Title:"):]).strip()
    return ""


def cell_text(cell, shared):
    kind = cell.get("t")
    if kind == "inlineStr":
        return "".join(node.text or "" for node in cell.iter("{%s}t" % NS["m"]))
    value = cell.find("m:v", NS)
    if value is None or value.text is None:
        return ""
    if kind == "s":
        return shared[int(value.text)]
    return value.text


def read_keys(path):
    tabs = {}
    with zipfile.ZipFile(path) as book:
        names = set(book.namelist())
        shared = []
        if "xl/sharedStrings.xml" in names:
            for item in ET.fromstring(book.read("xl/sharedStrings.xml")).findall("m:si", NS):
                shared.append("".join(node.text or "" for node in item.iter("{%s}t" % NS["m"])))
        rels = {}
        for rel in ET.fromstring(book.read("xl/_rels/workbook.xml.rels")):
            target = rel.get("Target").lstrip("/")
            rels[rel.get("Id")] = target if target.startswith("xl/") else "xl/" + target
        for sheet in ET.fromstring(book.read("xl/workbook.xml")).find("m:sheets", NS):
            title = sheet.get("name")
            if title in SKIP_TABS:
                continue
            keys = set()
            data = ET.fromstring(book.read(rels[sheet.get(REL)]))
            for cell in data.iter("{%s}c" % NS["m"]):
                ref = cell.get("r") or ""
                if re.match(r"^B\d+$", ref) and ref != "B1":
                    for line in cell_text(cell, shared).split("\n"):
                        if line.strip():
                            keys.add(line.strip())
            tabs[title] = keys
    return tabs


def lang_ids(path, reader):
    done = subprocess.run(["lua5.1", reader, path], capture_output=True, text=True)
    if done.returncode != 0:
        return None, done.stderr.strip()
    seen, ids = {}, []
    for line in done.stdout.split("\n"):
        if not line:
            continue
        sid, _, text = line.partition("\t")
        if sid not in seen:
            ids.append(sid)
        seen[sid] = re.sub(r"\\(.)", lambda m: "\n" if m.group(1) == "n" else m.group(1), text)
    return ids, seen


def short_key(sid, prefix):
    return sid[len(prefix):] if prefix and sid.startswith(prefix) else sid


if not os.path.isfile(WORKBOOK):
    print("USER TEXT INVENTORY CHECK SKIPPED: %s is not here (it stays on APH's machine and is never pushed)" % WORKBOOK)
    sys.exit(0)

tabs = read_keys(WORKBOOK)
accepted = None
if os.path.isfile(ACCEPTED):
    accepted = json.load(open(ACCEPTED, encoding="utf-8"))
with tempfile.NamedTemporaryFile("w", suffix=".lua", delete=False) as handle:
    handle.write(CAPTURE)
    reader = handle.name

bad, missing_tabs = [], []
projects = rows = changed = 0
try:
    for project in sorted(os.listdir(ROOT)):
        if audit_env.only_targets() and project not in audit_env.targets():
            continue
        found_manifest = manifest(project)
        if not found_manifest:
            continue
        projects += 1
        title = title_of(found_manifest)
        tab = next((name for name in (project, title) if name in tabs), None)
        lang = os.path.join(ROOT, project, "lang", "default.lua")
        if not os.path.isfile(lang):
            if tab is None and accepted is None:
                missing_tabs.append("%s (no tab named %r or %r)" % (project, project, title))
            continue
        ids, texts = lang_ids(lang, reader)
        if ids is None:
            bad.append((project, ["lang/default.lua did not run: %s" % texts]))
            continue
        prefix = next((m.group(1) for m in (re.match(r"^(SI_[A-Z0-9]+_)", sid) for sid in ids if not sid.startswith("SI_BINDING_NAME_")) if m), None)
        known = None if accepted is None else accepted.get(project, {})
        wanted = []
        for sid in ids:
            rows += 1
            if known is None or known.get(sid) != texts[sid]:
                wanted.append(sid)
        changed += len(wanted)
        if not wanted:
            continue
        if tab is None:
            missing_tabs.append("%s (no tab named %r or %r; %d new or changed key(s): %s)" % (project, project, title, len(wanted), ", ".join(short_key(sid, prefix) for sid in wanted)))
            continue
        absent = [short_key(sid, prefix) for sid in wanted if short_key(sid, prefix) not in tabs[tab] and sid not in tabs[tab]]
        if absent:
            bad.append((project, absent))
finally:
    os.unlink(reader)

if missing_tabs or bad:
    if accepted is None:
        print("USER TEXT INVENTORY CHECK FAILED: %s lists every player-visible string (no %s yet), and only APH edits it. List what is missing here for APH; never write the workbook unasked." % (WORKBOOK, os.path.basename(ACCEPTED)))
    else:
        print("USER TEXT INVENTORY CHECK FAILED: %s lists new and changed player-visible text, and only APH edits it. These keys are new or changed since %s and have no row. List them for APH; never write the workbook unasked." % (WORKBOOK, os.path.basename(ACCEPTED)))
    for entry in missing_tabs:
        print("  missing tab: " + entry)
    for project, keys in bad:
        print("  %s: %d lang key(s) with no row: %s" % (project, len(keys), ", ".join(keys)))
    sys.exit(1)
if accepted is None:
    print("USER TEXT INVENTORY CHECK OK: %d add-ons have a tab and all %d lang keys have a row (read only; the workbook was not written)" % (projects, rows))
else:
    print("USER TEXT INVENTORY CHECK OK: %d add-ons, %d lang keys, %d new or changed since %s, each with a row (read only; the workbook was not written)" % (projects, rows, changed, os.path.basename(ACCEPTED)))
