import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env

ROOT = audit_env.projects_root()
SOURCE = os.path.join(audit_env.esoui_dir(), "esoui")
DOCS = audit_env.docs_file()

GATE = re.compile(r"\b(?:ZO_IsConsoleOrGameCoreUI|IsConsoleUI|IsGameCoreUI|ZO_IsPlaystationPlatform|ZO_IsXboxPlatform)\s*\(")
LONG_COMMENT = re.compile(r"--\[(=*)\[.*?\]\1\]", re.S)
STRING = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'')
CALL = re.compile(r"(?<![\w.:])([A-Z]\w+)\s*\(")
DEFINE = re.compile(r"function\s+(?:[\w.:]+[.:])?(\w+)\s*\(|(?<![\w.:])(\w+)\s*=(?!=)")
SCENE = re.compile(r"\bZO_\w*Scene:New\(\s*\"([^\"]+)\"")
LITERAL = re.compile(r"[\"']([\w.]+)[\"']")
OPENS = re.compile(r"\b(?:SCENE_MANAGER\s*:\s*(?:Push|Show|CreateStackFromScratch)|MAIN_MENU_GAMEPAD\s*:\s*ShowScene)\s*\(")
ROUTE = re.compile(r"\bSelectMenuEntry(?:AndSubEntry)?\s*\(")
CONSOLE_TEST = re.compile(r"\b(?:ZO_IsConsoleOrGameCoreUI|IsConsoleUI)\s*\(")
GAME_TEST = re.compile(r"\bZO_IsConsoleOrGameCoreUI\s*\(")

HEAVY = {
    "gamepad_championPerks_root": "console flow turned every add-on off after APH-Stats opened Champion from its own code (APH, 2026-11-07)",
}
REVIEWED = {
    "gamepad_guild_hub": "GetNumberConsoleFriends runs only in the single-guild list, after the player picks a guild",
}
READY = {
    "gamepad_championPerks_root": {
        "needs": [r"\bconstellationsInitialized\b", r"\bIsAddOnMemoryLow\s*\("],
        "proofs": [r"self\.constellationsInitialized\s*=\s*true"],
        "why": "the game builds its constellations once a session and DataChanged clears the flag for a respec; open it only after that build, and never with add-on memory running high",
    },
    "mailGamepad": {
        "needs": [r"\bsend\.initialized\b"],
        "proofs": [
            r"function ZO_MailSend_Gamepad:PerformDeferredInitialization\(\)\s*if self\.initialized then return end\s*self\.initialized = true",
            r"local tabIndex = self\.initialTabIndex or ZO_MAIL_TAB_INDEX\.INBOX",
        ],
        "why": "GetNumberConsoleFriends runs from the Send tab's first build; once that has run, Mail opens on the Inbox, which never calls it",
    },
}
CONSTANT = re.compile(r"^[ \t]*local[ \t]+(\w+)[ \t]*=[ \t]*[\"']([\w.]+)[\"'][ \t]*$", re.M)
FUNCTION = re.compile(r"^(\t*)(?:local[ \t]+)?function\b")
NAME_CALL = re.compile(r"(?<![\w.:])(\w+)\s*\(")


def cut_comment(line):
    quote, index = None, 0
    while index < len(line):
        char = line[index]
        if quote:
            if char == "\\":
                index += 1
            elif char == quote:
                quote = None
        elif char in "\"'":
            quote = char
        elif line.startswith("--", index):
            return line[:index]
        index += 1
    return line


def indent(line):
    return len(line) - len(line.lstrip("\t"))


def body_from(lines, start):
    if re.search(r"\bend\s*$", lines[start]):
        return lines[start]
    close = re.compile(r"^%send\b" % FUNCTION.match(lines[start]).group(1))
    for stop in range(start + 1, len(lines)):
        if close.match(lines[stop]):
            return "\n".join(lines[start:stop + 1])
    return "\n".join(lines[start:])


def function_body(lines, index):
    for start in range(index, -1, -1):
        match = FUNCTION.match(lines[start])
        if not match:
            continue
        if start == index:
            if re.search(r"\bend\s*$", lines[start]):
                return lines[start]
            continue
        if len(match.group(1)) < indent(lines[index]):
            return body_from(lines, start)
    return ""


def helper_body(lines, name):
    pattern = re.compile(r"^\t*(?:local[ \t]+)?function[ \t]+%s\s*\(" % re.escape(name))
    for index, line in enumerate(lines):
        if pattern.match(line):
            return body_from(lines, index)
    return ""


def blank_long_comments(text):
    return LONG_COMMENT.sub(lambda match: "\n" * match.group(0).count("\n"), text)


def ready_gate(lines, index, needs):
    body = function_body(lines, index)
    reach = [body] + [helper_body(lines, name) for name in sorted(set(NAME_CALL.findall(body)))]
    joined = "\n".join(reach)
    return all(re.search(need, joined) for need in needs)


def strip_code(text):
    text = LONG_COMMENT.sub("", text)
    return "\n".join(STRING.sub('""', line).split("--", 1)[0] for line in text.split("\n"))


def read_source():
    raw, code = {}, {}
    for folder, dirs, names in os.walk(SOURCE):
        for name in names:
            if name.endswith(".lua"):
                path = os.path.join(folder, name)
                text = open(path, encoding="utf-8", errors="replace").read()
                raw[path] = LONG_COMMENT.sub("", text)
                code[path] = strip_code(text)
    return raw, code


def console_only_functions(code):
    documented = set(re.findall(r"^\* (\w+)\(", open(DOCS, encoding="utf-8", errors="replace").read(), re.M))
    defined = set()
    for text in code.values():
        for match in DEFINE.finditer(text):
            defined.add(match.group(1) or match.group(2))
    found = set()
    ingame = os.sep + "ingame" + os.sep
    for path, text in code.items():
        if ingame not in path:
            continue
        lines = text.split("\n")
        for index, line in enumerate(lines):
            for match in CALL.finditer(line):
                name = match.group(1)
                if name in found or name in documented or name in defined or name.startswith("ZO_"):
                    continue
                if GATE.search("\n".join(lines[max(0, index - 3):index + 1])):
                    found.add(name)
    return found


def screens_calling(raw, code, functions):
    screens = {}
    ingame = os.sep + "ingame" + os.sep
    for path, text in raw.items():
        if ingame not in path:
            continue
        for scene in SCENE.findall(text):
            folder = os.path.dirname(path)
            stem = re.sub(r"(_gamepad)?\.lua$", "", os.path.basename(path))
            for name in sorted(os.listdir(folder)):
                if not (name.endswith(".lua") and name.startswith(stem)):
                    continue
                sibling = os.path.join(folder, name)
                lines = code.get(sibling, "").split("\n")
                for index, line in enumerate(lines):
                    hit = next((match.group(1) for match in CALL.finditer(line) if match.group(1) in functions), None)
                    if hit and scene not in screens:
                        screens[scene] = "%s calls %s at %s:%d" % (scene, hit, os.path.relpath(sibling, SOURCE), index + 1)
    return screens


if not os.path.isdir(SOURCE) or not os.path.isfile(DOCS):
    print("CONSOLE-ONLY SCREENS CHECK FAILED: the game source or ESOUIDocumentation.txt is missing (%s)" % SOURCE)
    sys.exit(1)

raw, code = read_source()
functions = console_only_functions(code)
screens = screens_calling(raw, code, functions)
watched = {scene: why for scene, why in screens.items() if scene not in REVIEWED}
for scene, why in HEAVY.items():
    watched.setdefault(scene, why)

game_code = "\n".join(code.values())
stale = []
for scene, gate in READY.items():
    for proof in gate["proofs"]:
        if not re.search(proof, game_code):
            stale.append("%s: the game source no longer matches %s, so the ready gate for it is unproven" % (scene, proof))
if stale:
    print("CONSOLE-ONLY SCREENS CHECK FAILED: a ready gate rests on game code that changed. Recheck when the game builds these screens before letting add-on code open them.")
    for entry in stale:
        print("  " + entry)
    sys.exit(1)

bad, checked, routed, ready = [], 0, 0, 0
for project in sorted(os.listdir(ROOT)):
    if audit_env.only_targets() and project not in audit_env.targets():
        continue
    files = []
    for folder, dirs, names in os.walk(os.path.join(ROOT, project)):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        files += [os.path.join(folder, name) for name in names if name.endswith(".lua")]
    texts = {}
    for path in files:
        text = blank_long_comments(open(path, encoding="utf-8", errors="replace").read())
        texts[path] = "\n".join(cut_comment(line) for line in text.split("\n"))
    project_routes = any(CONSOLE_TEST.search(text) and ROUTE.search(text) for text in texts.values())
    for path, text in texts.items():
        checked += 1
        named = sorted({scene for scene in LITERAL.findall(text) if scene in watched})
        if not named:
            continue
        opens = OPENS.search(text) is not None
        has_route = CONSOLE_TEST.search(text) is not None and ROUTE.search(text) is not None
        lines = text.split("\n")
        constants = {name: scene for name, scene in CONSTANT.findall(text) if scene in watched}
        direct_opens = {}
        for index, source_line in enumerate(lines):
            match = OPENS.search(source_line)
            if not match:
                continue
            rest = source_line[match.end():]
            for scene in LITERAL.findall(rest):
                if scene in watched:
                    direct_opens.setdefault(scene, []).append(index)
            for name in re.findall(r"(?<![\w.:\"'])(\w+)(?![\w\"'])", rest):
                if name in constants:
                    direct_opens.setdefault(constants[name], []).append(index)
        for scene in named:
            line = text.count("\n", 0, text.find(scene)) + 1
            gated = GAME_TEST.search("\n".join(lines[max(0, line - 4):line])) is not None
            ungated = [index for index in direct_opens.get(scene, []) if scene not in READY or not ready_gate(lines, index, READY[scene]["needs"])]
            if ungated:
                for index in ungated:
                    why = READY[scene]["why"] if scene in READY else watched[scene]
                    bad.append("%s:%d  opens %s straight from add-on code; %s" % (path, index + 1, scene, why))
                continue
            if direct_opens.get(scene):
                ready += len(direct_opens[scene])
            if gated:
                routed += 1
            elif opens and not has_route:
                bad.append("%s:%d  names %s and opens scenes, with no console route; %s" % (path, line, scene, watched[scene]))
            elif not opens and not project_routes:
                bad.append("%s:%d  names %s, and nothing in %s picks it from the main menu on console; %s" % (path, line, scene, project, watched[scene]))
            else:
                routed += 1

if bad:
    print("CONSOLE-ONLY SCREENS CHECK FAILED: these screens call functions that only exist on console and are missing from ESOUIDocumentation. Opened from add-on code on console or in console flow, they throw a private function error. On console, show the main menu and pick the entry with MAIN_MENU_GAMEPAD:SelectMenuEntry or SelectMenuEntryAndSubEntry so the player opens it, or send console elsewhere behind ZO_IsConsoleOrGameCoreUI(), the game's own test.")
    for entry in bad:
        print("  " + entry)
    sys.exit(1)
print("CONSOLE-ONLY SCREENS CHECK OK: %d console-only functions in the game source, %d screens call them or are watched (%s); %d add-on mentions go through the main menu pick and %d direct opens wait for the game's own build (%s) in %d Lua files"
      % (len(functions), len(watched), ", ".join(sorted(watched)), routed, ready, ", ".join(sorted(READY)), checked))
