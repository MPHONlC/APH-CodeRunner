import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env
import lua_text

ROOT = audit_env.projects_root()
EVENTS = [
    "EVENT_INVENTORY_SINGLE_SLOT_UPDATE",
    "EVENT_INVENTORY_FULL_UPDATE",
    "EVENT_CURRENCY_UPDATE",
    "EVENT_MONEY_UPDATE",
    "EVENT_TELVAR_STONE_UPDATE",
    "EVENT_ALLIANCE_POINT_UPDATE",
]
FILTERED = "EVENT_INVENTORY_SINGLE_SLOT_UPDATE"
HEAVY = re.compile(
    r"\bZO_ScrollList_Commit\s*\(|\bRefreshAllInventories\s*\(|:\s*UpdateList\s*\(|:\s*RefreshList\s*\(|:\s*RefreshAll\s*\(|"
    r"\bRefreshFilteredList\s*\(|:\s*RefreshInventory\s*\(|\bfor\b[^\n]*\bGetBag(?:Useable)?Size\s*\("
)
NAME = r"[A-Za-z_][\w.:]*"


def events_in_docs():
    docs = audit_env.docs_file()
    if not os.path.isfile(docs):
        return set()
    text = open(docs, encoding="utf-8", errors="replace").read()
    return {name for name in EVENTS if re.search(r"^\* %s\b" % name, text, re.M)}


def handler_body(code, found, start):
    for kind, begin, end in found:
        if kind == "function" and begin == start:
            return begin, end
    return None


def named_body(code, found, name):
    simple = name.split(".")[-1].split(":")[-1]
    pattern = re.compile(r"(?:\blocal\s+function\s+%s\s*\(|\bfunction\s+%s\s*\(|\b%s\s*=\s*function\s*\()" % (
        re.escape(simple), re.escape(name).replace(r"\:", "[.:]"), re.escape(simple)))
    match = pattern.search(code)
    if not match:
        return None
    start = code.rfind("function", match.start(), match.end())
    return handler_body(code, found, start)


def heavy_calls(code, found, body):
    begin, end = body
    nested = [(b, e) for kind, b, e in found if kind == "function" and begin < b and e <= end]
    hits = []
    for match in HEAVY.finditer(code, begin, end):
        if any(b < match.start() < e for b, e in nested):
            continue
        hits.append(match)
    return hits


known = events_in_docs()
if len(known) < 4:
    print("EVENT COST CHECK FAILED: ESOUIDocumentation.txt at %s lists %d of the watched events. Point the audit at a current copy." % (audit_env.docs_file(), len(known)))
    sys.exit(1)
watched = sorted(known)
TARGET = r"(function\b(?=\s*\()|%s(?=\s*[,)]))" % NAME
REGISTER = re.compile(r"(?<![\w.])(%s)\s*,\s*%s" % ("|".join(watched), TARGET))
REG_CALL = re.compile(r"(?<![\w.])RegisterForEvent\s*\(\s*([^,()]+(?:\([^()]*\))?)\s*,\s*%s\b" % FILTERED)
FILTER_CALL = re.compile(r"\bAddFilterForEvent\s*\(\s*([^,()]+(?:\([^()]*\))?)\s*,\s*%s\b" % FILTERED)
LAM_CLOSED = re.compile(r"RegisterCallback\s*\(\s*(\"[^\"\n]*\")\s*,\s*%s" % TARGET)

bad = []
files = handlers = 0
for project in sorted(os.listdir(ROOT)):
    if audit_env.only_targets() and project not in audit_env.targets():
        continue
    for folder, dirs, names in os.walk(os.path.join(ROOT, project)):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in names:
            if not name.endswith(".lua"):
                continue
            path = os.path.join(folder, name)
            files += 1
            raw = open(path, encoding="utf-8", errors="replace").read()
            code = lua_text.code_only(raw)
            found = None
            for match in list(REGISTER.finditer(code)) + list(LAM_CLOSED.finditer(code)):
                target = match.group(match.lastindex)
                if target.startswith("REGISTER_FILTER_"):
                    continue
                if match.re is LAM_CLOSED and raw[match.start(1):match.end(1)] != '"LAM-PanelClosed"':
                    continue
                if code[:match.start()].rstrip().endswith(("UnregisterForEvent(", "AddFilterForEvent(")):
                    continue
                found = found if found is not None else lua_text.blocks(code)
                body = handler_body(code, found, match.start(match.lastindex)) if target == "function" else named_body(code, found, target)
                if not body:
                    continue
                handlers += 1
                what = match.group(1) if match.re is REGISTER else "LAM-PanelClosed"
                for hit in heavy_calls(code, found, body):
                    bad.append("%s:%d  %s handler runs %s on every event; mark the view dirty and refresh once, later or when it shows" % (
                        path, lua_text.line_of(code, hit.start()), what, hit.group(0).strip().rstrip("(").strip()))
            filtered = {raw[m.start(1):m.end(1)].strip() for m in FILTER_CALL.finditer(code)}
            for match in REG_CALL.finditer(code):
                namespace = raw[match.start(1):match.end(1)].strip()
                if namespace not in filtered:
                    bad.append("%s:%d  %s registered under %s with no AddFilterForEvent for it; filter by bag (REGISTER_FILTER_BAG_ID) or update reason" % (
                        path, lua_text.line_of(code, match.start()), FILTERED, namespace))

bad = list(dict.fromkeys(bad))
if bad:
    print("EVENT COST CHECK FAILED: inventory and currency events fire in bursts (a loot pickup, an armory swap, a craft or a sale can send dozens in one frame), and each refresh of a list runs every row's setup and filter again. An ESOProfiler capture (eso.live.10.2.9) shows one slot update holding the game for 4.4 s inside FCOItemSaver and AutoCategory list code.")
    for entry in bad:
        print("  " + entry)
    sys.exit(1)
print("EVENT COST CHECK OK: %d inventory, currency and LAM-PanelClosed handlers in %d Lua files mark work instead of rebuilding lists, and every single-slot registration is filtered (%d events read from the documentation)" % (handlers, files, len(watched)))
