import glob
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env
import lua_text

ROOT = audit_env.projects_root()
OPTIONAL = re.compile(r"^## OptionalDependsOn:(.*)$", re.M)
GLOBALS = {
    "LibAddonMenu-2.0": ["LibAddonMenu2"],
    "LibHarvensAddonSettings": ["LibHarvensAddonSettings"],
    "LibGroupBroadcast": ["LibGroupBroadcast"],
    "LibDebugLogger": ["LibDebugLogger"],
    "LibQuestData": ["LibQuestData"],
    "TamrielTradeCentre": ["TamrielTradeCentre", "TamrielTradeCentrePrice"],
    "LibEsoHubPrices": ["LibEsoHubPrices"],
    "TSCPriceFetcher2": ["TSCPriceDataAPI"],
    "LibPrice": ["LibPrice"],
    "LibHistoire": ["LibHistoire"],
    "AutoLuaMemoryCleaner": ["AutoLuaMemoryCleaner"],
    "LibAPH": ["LibAPH"],
    "LibAPH-ccessibilityFonts": ["LibAPHccessibilityFonts"],
    "IIfA": ["IIfA"],
    "AddonSelector": ["AddonSelector"],
    "PerfectPixel": ["PerfectPixel"],
    "BeamMeUp": ["BMU"],
    "LibCompression": ["LibCompression"],
    "LibAsync": ["LibAsync"],
}
LOAD_ORDER_ONLY = {
    ("APH-OnManager", "PerfectPixel"): "AoM loads after PerfectPixel so its Add-Ons menu changes land on top of PerfectPixel's skin",
}
LIBAPH_READERS = {
    "LibAddonMenu-2.0": re.compile(r"\blam\s*=\s*\{"),
    "LibHarvensAddonSettings": re.compile(r"\blhas\s*=\s*\{"),
    "LibQuestData": re.compile(r"\bLibAPH\.(?:FindQuestGivers|PickQuestGiverMap)\b"),
}
NAMED_LOOKUP = re.compile(r"""rawget\(\s*_G\s*,\s*(["'])([A-Za-z_]\w*)\1\s*\)|_G\[\s*(["'])([A-Za-z_]\w*)\3\s*\]""")
FUNCTION_DEF = re.compile(r"\bfunction\s+([A-Za-z_][\w\.:]*)\s*\(\s*\)")
LOCAL_FUNCTION_DEF = re.compile(r"\blocal\s+function\s+([A-Za-z_]\w*)\s*\(\s*\)")
DISABLED = re.compile(r"\bdisabled\s*=\s*function\s*\(\s*\)\s*return\s+(.+?)\s+end\b")
ABSENCE_CALL = re.compile(r"^(?:not\s+([\w\.:]+)\s*\(\s*\)|([\w\.:]+)\s*\(\s*\)\s*(?:==\s*nil|==\s*false|~=\s*true))$")
HANDLER = re.compile(r"<(Down|Up|Pressed|Released)>(.*?)</\1>", re.S)
ALLOWED_WORDS = {"not", "and", "or", "nil", "type", "true", "false", "IsConsoleUI"}


def manifest_of(folder, project):
    for ext in (".addon", ".txt"):
        path = os.path.join(folder, project + ext)
        if os.path.isfile(path):
            return path
    return None


def unquote_lookups(text):
    return NAMED_LOOKUP.sub(lambda m: " %s " % (m.group(2) or m.group(4)), text)


def words_outside_members(expr):
    found = []
    for match in lua_text.WORD.finditer(expr):
        before = expr[match.start() - 1] if match.start() > 0 else ""
        if before in ".:":
            continue
        found.append(match.group(0))
    return found


bad, unknown, checked = [], [], 0
for project in audit_env.targets():
    folder = os.path.join(ROOT, project)
    manifest = manifest_of(folder, project)
    if not manifest:
        continue
    names = []
    for line in OPTIONAL.findall(open(manifest, encoding="utf-8", errors="replace").read()):
        names += [item.split(">=")[0] for item in line.split()]
    if not names:
        continue
    checked += 1
    optional_globals = {}
    for name in names:
        if name not in GLOBALS:
            unknown.append("%s: %s" % (project, name))
            continue
        for global_name in GLOBALS[name]:
            optional_globals[global_name] = name
    global_pattern = re.compile(r"(?<![\w\.:])(%s)\b" % "|".join(re.escape(g) for g in sorted(optional_globals, key=len, reverse=True))) if optional_globals else None
    sources = {}
    referenced = set()
    for path in sorted(glob.glob(os.path.join(folder, "**", "*.lua"), recursive=True)):
        rel = os.path.relpath(path, folder)
        if rel.split(os.sep)[0] in ("lang", "DATA"):
            continue
        raw = open(path, encoding="utf-8", errors="replace").read()
        for line in raw.splitlines():
            if "RegisterAddonDependencies" in line:
                continue
            for name in names:
                if re.search(r"""(["'])%s\1""" % re.escape(name), line) or (name in LIBAPH_READERS and LIBAPH_READERS[name].search(line)):
                    referenced.add(name)
        sources[path] = lua_text.code_only(unquote_lookups(raw))
    presence = set()
    for path, code in sources.items():
        if not global_pattern:
            break
        for match in global_pattern.finditer(code):
            referenced.add(optional_globals[match.group(1)])
        found = lua_text.blocks(code)
        for definition in list(FUNCTION_DEF.finditer(code)) + list(LOCAL_FUNCTION_DEF.finditer(code)):
            body = lua_text.enclosing_function(code, definition.end(), found)
            if body and global_pattern.search(code[body[0]:body[1]]):
                full = definition.group(1)
                presence.add(full)
                presence.add(re.split(r"[\.:]", full)[-1])
    for name in names:
        if name in GLOBALS and name not in referenced and (project, name) not in LOAD_ORDER_ONLY:
            bad.append("%s: optional dependency %s is never read in its Lua code (looked for %s); drop it from the manifest or gate a feature on it" % (project, name, ", ".join(GLOBALS[name])))
    for path, code in sources.items():
        rel = os.path.relpath(path, ROOT)
        for match in DISABLED.finditer(code):
            expr = match.group(1).strip()
            words = words_outside_members(expr)
            only_presence = bool(words) and any(w in optional_globals for w in words) and all(w in optional_globals or w in ALLOWED_WORDS for w in words)
            call = ABSENCE_CALL.match(expr)
            called = call and (call.group(1) or call.group(2))
            via_helper = called and (called in presence or re.split(r"[\.:]", called)[-1] in presence)
            if only_presence or via_helper:
                bad.append("%s:%d  disabled = function() return %s end  (greys out a setting that only needs an optional add-on; leave the control out when that add-on isn't loaded)" % (rel, lua_text.line_of(code, match.start()), expr[:100]))
    bindings = os.path.join(folder, "Bindings.xml")
    if global_pattern and os.path.isfile(bindings):
        text = open(bindings, encoding="utf-8", errors="replace").read()
        for match in HANDLER.finditer(text):
            body = lua_text.code_only(match.group(2))
            hit = re.search(r"(?<![\w\.:])(%s)\s*[\.:\[]" % "|".join(re.escape(g) for g in optional_globals), body)
            if hit:
                line = text.count("\n", 0, match.start()) + 1
                bad.append("%s:%d  key handler indexes %s, which belongs to optional %s; call a function of the add-on that checks for it" % (os.path.relpath(bindings, ROOT), line, hit.group(1), optional_globals[hit.group(1)]))

if unknown:
    print("OPTIONAL FEATURES CHECK FAILED: optional dependencies this check doesn't know; add their globals to GLOBALS in check_optional_features.py")
    for entry in unknown:
        print("  " + entry)
    sys.exit(1)
if bad:
    print("OPTIONAL FEATURES CHECK FAILED: a feature that needs an optional add-on must build no settings, register no commands and name no keys when that add-on isn't loaded, and key handlers must not read its globals")
    for entry in bad:
        print("  " + entry)
    sys.exit(1)
print("OPTIONAL FEATURES CHECK OK: %d projects with optional dependencies; each one is read, no setting greys out only for a missing add-on, no key handler reads one" % checked)
