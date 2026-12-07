import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env
import lua_text

ROOT = audit_env.projects_root()
GAMEPAD_INFO = re.compile(r"\bgamepadInfo\s*=\s*\{")
FLAG = re.compile(r"\ballowRightStickPassThrough\s*=")
GAME_SOURCE = os.path.join(audit_env.esoui_dir(), "esoui", "libraries", "zo_dialog", "gamepad", "zo_genericdialog_gamepad.lua")


def table_end(code, start):
    depth, index = 0, start
    while index < len(code):
        if code[index] == "{":
            depth += 1
        elif code[index] == "}":
            depth -= 1
            if depth == 0:
                return index
        index += 1
    return len(code)


def game_still_eats_right_stick():
    if not os.path.isfile(GAME_SOURCE):
        return None
    text = open(GAME_SOURCE, encoding="utf-8", errors="replace").read()
    return "allowRightStickPassThrough" in text and "ZO_SCROLL_SHARED_INPUT:Consume()" in text


bad = []
checked = dialogs = 0
for project in sorted(os.listdir(ROOT)):
    if audit_env.only_targets() and project not in audit_env.targets():
        continue
    for folder, dirs, names in os.walk(os.path.join(ROOT, project)):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in names:
            if not name.endswith(".lua"):
                continue
            path = os.path.join(folder, name)
            checked += 1
            code = lua_text.code_only(open(path, encoding="utf-8", errors="replace").read())
            for match in GAMEPAD_INFO.finditer(code):
                dialogs += 1
                brace = code.index("{", match.start())
                body = code[brace:table_end(code, brace) + 1]
                if not FLAG.search(body):
                    line = lua_text.line_of(code, match.start())
                    bad.append("%s:%d  gamepadInfo has no allowRightStickPassThrough; add allowRightStickPassThrough = true so the right stick can scroll the tooltip or long text" % (path, line))

eats = game_still_eats_right_stick()
if eats is False:
    print("DIALOG RIGHT STICK CHECK FAILED: zo_genericdialog_gamepad.lua no longer reads allowRightStickPassThrough or consumes ZO_SCROLL_SHARED_INPUT. Read the new game code and update this check.")
    sys.exit(1)
if bad:
    print("DIALOG RIGHT STICK CHECK FAILED: a gamepad dialog eats the right stick unless its gamepadInfo sets allowRightStickPassThrough (zo_genericdialog_gamepad.lua, ZO_GenericGamepadDialog_UpdateDirectionalInput), so its tooltip and long text can't scroll. Set it to true, or to false on purpose.")
    for entry in bad:
        print("  " + entry)
    sys.exit(1)
print("DIALOG RIGHT STICK CHECK OK: %d gamepad dialogs name allowRightStickPassThrough in %d Lua files" % (dialogs, checked))
