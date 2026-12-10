import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env

ROOT = audit_env.projects_root()
SOURCE = os.path.join(audit_env.esoui_dir(), "esoui")

LONG_COMMENT = re.compile(r"--\[(=*)\[.*?\]\1\]", re.S)
STRING = re.compile(r'"(?:\\.|[^"\\\n])*"|\'(?:\\.|[^\'\\\n])*\'')
DEFINE = re.compile(r"^[ \t]*function[ \t]+(?:([\w.]+)([.:]))?(\w+)[ \t]*\(([^)]*)\)", re.M)
FUNCTION = re.compile(r"^([ \t]*)(?:local[ \t]+)?function\b")
CALL = re.compile(r"(^|[^\w.])(:)?(\w+)\s*\(")
SAFE_ROUTE = "SharedChatSystem.StartTextEntry(chat, text, channel, target), after chat:SetHUDEnabled(true) and ZO_Dialogs_IsShowingDialog()/chat:ShouldTextEntryBeBlocked() checks, then chat.textEntry:GetEditControl():TakeFocus() and edit:InsertText(link)"


def blank(text):
    text = LONG_COMMENT.sub(lambda match: "\n" * match.group(0).count("\n"), text)
    lines = []
    for line in text.split("\n"):
        line = STRING.sub('""', line)
        lines.append(line.split("--", 1)[0])
    return "\n".join(lines)


def call_args(text, open_at):
    depth, start, args = 0, open_at + 1, []
    for index in range(open_at, len(text)):
        char = text[index]
        if char in "({[":
            depth += 1
        elif char in ")}]":
            depth -= 1
            if depth == 0:
                piece = text[start:index].strip()
                if piece or args:
                    args.append(piece)
                return args
        elif char == "," and depth == 1:
            args.append(text[start:index].strip())
            start = index + 1
    return args


def block_end(lines, first):
    lead = re.match(r"[ \t]*", lines[first]).group(0)
    if re.search(r"\bend\s*$", lines[first]):
        return first
    close = re.compile(r"^%send\b" % re.escape(lead))
    return next((index for index in range(first + 1, len(lines)) if close.match(lines[index])), len(lines) - 1)


def own_lines(lines, first, last):
    kept, index = [lines[first]], first + 1
    while index <= last:
        if FUNCTION.match(lines[index]) and index < last:
            index = block_end(lines, index) + 1
            continue
        kept.append(lines[index])
        index += 1
    return "\n".join(kept)


def bodies(text):
    lines = text.split("\n")
    found = []
    for match in DEFINE.finditer(text):
        first = text.count("\n", 0, match.start())
        last = block_end(lines, first)
        params = [param.strip() for param in match.group(4).split(",") if param.strip()]
        found.append((match.group(3), match.group(2) == ":", params, own_lines(lines, first, last)))
    return found


def names_defined_elsewhere(chat_paths):
    names = set()
    for folder, dirs, files in os.walk(SOURCE):
        for name in files:
            path = os.path.join(folder, name)
            if name.endswith(".lua") and path not in chat_paths:
                text = open(path, encoding="utf-8", errors="replace").read()
                names.update(match.group(3) for match in DEFINE.finditer(text))
    return names


def read_chat_source():
    texts = {}
    chat_dir = os.path.join(SOURCE, "ingame", "chatsystem")
    for folder, dirs, names in os.walk(chat_dir):
        for name in names:
            if name.endswith(".lua"):
                texts[os.path.join(folder, name)] = blank(open(os.path.join(folder, name), encoding="utf-8", errors="replace").read())
    link = os.path.join(SOURCE, "libraries", "utility", "zo_linkhandler.lua")
    if os.path.isfile(link):
        texts[link] = blank(open(link, encoding="utf-8", errors="replace").read())
    return texts


def derive(texts):
    pad = os.path.join(SOURCE, "ingame", "chatsystem", "gamepad", "gamepadchatsystem.lua")
    pad_body = next((body for name, method, params, body in bodies(texts.get(pad, "")) if name == "StartTextEntry"), "")
    sets = re.search(r"if\s+not\s+dontShowHUDWindow\s+then[^\n]*\n\s*SetSetting\s*\(", pad_body)
    shared = os.path.join(SOURCE, "ingame", "chatsystem", "sharedchatsystem.lua")
    shared_body = next((body for name, method, params, body in bodies(texts.get(shared, "")) if name == "StartTextEntry"), None)
    if not sets or shared_body is None or "SetSetting" in shared_body:
        return None
    elsewhere = names_defined_elsewhere(set(texts))
    methods = {name for text in texts.values() for name, method, params, body in bodies(text) if method}
    risky = {"StartTextEntry": 4}
    events = set()
    every = [entry for text in texts.values() for entry in bodies(text)]
    changed = True
    while changed:
        changed = False
        for name, method, params, body in every:
            if risky.get(name) == 0 or (method and name in elsewhere):
                continue
            verdict = None
            for call in CALL.finditer(body):
                callee = call.group(3)
                if callee == name or callee not in risky:
                    continue
                need = risky[callee]
                if need == 0:
                    verdict = 0
                    break
                args = call_args(body, call.end() - 1)
                flag = args[need - 1] if len(args) >= need else "nil"
                if flag in ("nil", "false"):
                    verdict = 0
                    break
                if len(params) >= need and flag == params[need - 1]:
                    verdict = need
            if verdict is None and any(event in events for event in re.findall(r"FireCallbacks\s*\(\s*[\w.]*?\b(\w+_EVENT)\b", body)):
                verdict = 0
            if verdict is not None and (name not in risky or verdict < risky[name]):
                risky[name] = verdict
                changed = True
        for text in texts.values():
            for event, handler in re.findall(r"RegisterCallback\s*\(\s*[\w.]*?\b(\w+_EVENT)\b\s*,\s*(\w+)\s*\)", text):
                if event in events:
                    continue
                lines = text.split("\n")
                start = next((index for index, line in enumerate(lines) if re.match(r"[ \t]*local[ \t]+function[ \t]+%s\s*\(" % re.escape(handler), line)), None)
                if start is None:
                    continue
                body = "\n".join(lines[start:block_end(lines, start) + 1])
                if any(risky.get(call.group(3)) == 0 for call in CALL.finditer(body)):
                    events.add(event)
                    changed = True
    return risky, events, methods


def enclosing(lines, index):
    for start in range(index, -1, -1):
        match = FUNCTION.match(lines[start])
        if match and (start < index or re.search(r"\bend\s*$", lines[start])):
            if start == index:
                return lines[start]
            if len(match.group(1)) >= len(re.match(r"[ \t]*", lines[index]).group(0)):
                continue
            close = re.compile(r"^%send\b" % re.escape(match.group(1)))
            last = next((stop for stop in range(start + 1, len(lines)) if close.match(lines[stop])), len(lines) - 1)
            return "\n".join(lines[start:last + 1])
    return "\n".join(lines)


if not os.path.isdir(SOURCE):
    print("GAMEPAD CHAT ENTRY CHECK FAILED: the game source is missing (%s)" % SOURCE)
    sys.exit(1)

derived = derive(read_chat_source())
if derived is None:
    print("GAMEPAD CHAT ENTRY CHECK FAILED: ZO_GamepadChatSystem:StartTextEntry no longer calls SetSetting behind 'if not dontShowHUDWindow', or SharedChatSystem:StartTextEntry now does. Recheck the gamepad chat route in the game source before trusting this check.")
    sys.exit(1)
risky, events, methods = derived
bad, checked, guarded = [], 0, 0
for project in sorted(os.listdir(ROOT)):
    if audit_env.only_targets() and project not in audit_env.targets():
        continue
    for folder, dirs, names in os.walk(os.path.join(ROOT, project)):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for file_name in names:
            if not file_name.endswith(".lua"):
                continue
            path = os.path.join(folder, file_name)
            text = blank(open(path, encoding="utf-8", errors="replace").read())
            lines = text.split("\n")
            checked += 1
            hits = []
            for call in CALL.finditer(text):
                name = call.group(3)
                if name not in risky:
                    continue
                if call.start(3) > 0 and text[call.start(3) - 1] == ".":
                    continue
                as_method = call.group(1) == ":" or call.group(2) == ":"
                if as_method != (name in methods):
                    continue
                line_start = text.rfind("\n", 0, call.start(3)) + 1
                if re.match(r"[ \t]*(?:local[ \t]+)?function\b", text[line_start:call.start(3)]):
                    continue
                need = risky[name]
                if need:
                    args = call_args(text, call.end() - 1)
                    if len(args) >= need and args[need - 1] not in ("nil", "false"):
                        continue
                hits.append((text.count("\n", 0, call.start(3)), (":" if as_method else "") + name))
            for index, line in enumerate(lines):
                for event in events:
                    if re.search(r"FireCallbacks\s*\([^\n]*\b%s\b" % event, line):
                        hits.append((index, event))
            for index, name in hits:
                if "GAMEPAD_CHAT_SYSTEM" in enclosing(lines, index):
                    guarded += 1
                    continue
                bad.append("%s:%d  %s reaches ZO_GamepadChatSystem:StartTextEntry without dontShowHUDWindow, which calls the private SetSetting" % (path, index + 1, name))

if bad:
    print("GAMEPAD CHAT ENTRY CHECK FAILED: with gamepad chat (console, console flow, PC gamepad UI) these calls end in GamepadChatSystem.lua SetSetting, a private function, and throw 'Attempt to access a private function SetSetting from insecure code'. Branch on ZO_GetChatSystem() == GAMEPAD_CHAT_SYSTEM and use " + SAFE_ROUTE + ".")
    for entry in bad:
        print("  " + entry)
    sys.exit(1)
print("GAMEPAD CHAT ENTRY CHECK OK: the game's gamepad StartTextEntry still calls SetSetting without dontShowHUDWindow; %d entry points reach it (%s, events %s); %d calls branch on GAMEPAD_CHAT_SYSTEM in %d Lua files"
      % (len(risky), ", ".join(sorted(risky)), ", ".join(sorted(events)) or "none", guarded, checked))
