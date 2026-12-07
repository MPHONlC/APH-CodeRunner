import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env
import lua_text

ROOT = audit_env.projects_root()
URL_CALL = re.compile(r"(?<![\w])(RequestOpenUnsafeURL|(?:LibAPH\s*\.\s*)?OpenURL)\s*\(")
PANEL = re.compile(r"\btype\s*=\s*\"panel\"")
LINK_KEY = re.compile(r"\b(website|feedback|translation|donation)\s*=\s*[^\s,}]")
CONSOLE_ROWS = re.compile(r"\b(?:AppendConsoleLinks|ConsoleLinkControls)\s*\(")
OWN_CONSOLE_ROW = re.compile(r"\bST_BUTTON\b")
EARLY_RETURN = re.compile(r"\bif\s+IsConsoleUI\s*\(\s*\)\s+then\s+return\b")
NOT_CONSOLE = re.compile(r"^if\s+not\s+IsConsoleUI\s*\(\s*\)\s+then\b")


def console_capable(project):
    folder = os.path.join(ROOT, project)
    return os.path.isfile(os.path.join(folder, project + ".addon"))


def table_around(code, position):
    depth, start = 0, None
    for index in range(position, -1, -1):
        char = code[index]
        if char == "}":
            depth += 1
        elif char == "{":
            if depth == 0:
                start = index
                break
            depth -= 1
    if start is None:
        return None
    depth = 0
    for index in range(start, len(code)):
        char = code[index]
        if char == "{":
            depth += 1
        elif char == "}":
            depth -= 1
            if depth == 0:
                return start, index + 1
    return start, len(code)


def gated_off_console(code, position, found):
    scope = lua_text.enclosing_function(code, position, found)
    start = scope[0] if scope else 0
    if EARLY_RETURN.search(code, start, position):
        return "an `if IsConsoleUI() then return` comes before it"
    for kind, block_start, block_end in found:
        if kind != "if" or not (block_start < position < block_end) or block_start < start:
            continue
        head = code[block_start:code.find("then", block_start) + 4]
        if NOT_CONSOLE.match(head) and " or " not in head:
            return "it sits inside `if not IsConsoleUI() then`"
    return None


bad = []
checked = calls = panels = 0
for project in sorted(os.listdir(ROOT)):
    if audit_env.only_targets() and project not in audit_env.targets():
        continue
    if not os.path.isdir(os.path.join(ROOT, project)):
        continue
    console = console_capable(project)
    for folder, dirs, files in os.walk(os.path.join(ROOT, project)):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__", "lang")]
        for name in files:
            if not name.endswith(".lua"):
                continue
            path = os.path.join(folder, name)
            checked += 1
            raw = open(path, encoding="utf-8", errors="replace").read()
            code = lua_text.code_only(raw)
            found = None
            for match in URL_CALL.finditer(code):
                if code[:match.start()].rstrip().endswith("function"):
                    continue
                calls += 1
                found = found if found is not None else lua_text.blocks(code)
                reason = gated_off_console(code, match.start(), found)
                if reason:
                    bad.append("%s:%d  %s is kept off console: %s" % (path, lua_text.line_of(code, match.start()), match.group(1).replace(" ", ""), reason))
            if not console:
                continue
            for match in PANEL.finditer(raw):
                span = table_around(code, match.start())
                if not span or not LINK_KEY.search(raw, span[0], span[1]):
                    continue
                panels += 1
                if CONSOLE_ROWS.search(code) or (OWN_CONSOLE_ROW.search(code) and re.search(r"\bRequestOpenUnsafeURL\s*\(", code)):
                    continue
                bad.append("%s:%d  the settings panel header has links, and LibAddonMenu drops header links on console; pass the controls through LibAPH.AppendConsoleLinks(controls, header) (or build console rows that call RequestOpenUnsafeURL)" % (path, lua_text.line_of(code, match.start())))

if bad:
    print("CONSOLE URLS CHECK FAILED: links open on console through RequestOpenUnsafeURL, which shows the game's own gamepad confirm dialog (TSC Data Hub ships on console relying on it). Don't gate a link off console; on console, give it a settings row. Pastebin is the one link left PC-only, because console has no clipboard to paste from.")
    for entry in bad:
        print("  " + entry)
    sys.exit(1)
print("CONSOLE URLS CHECK OK: %d URL calls open on every platform and %d settings panels with header links also list them on console, in %d Lua files" % (calls, panels, checked))
