import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env
import lua_text

ROOT = audit_env.projects_root()
DOC_JUMP = re.compile(r"^\* ((?:Request)?JumpTo\w+|FastTravelTo\w+)\((.*)$", re.M)
NOT_TRAVEL = re.compile(r"Menu|Assistance|Intro")
CLOSES = re.compile(r"\bSCENE_MANAGER\s*:\s*(?:ShowBaseScene|RequestShowLeaderBaseScene)\s*\(")
GAME_PAIR = re.compile(r"\b((?:Request)?JumpTo\w+|FastTravelTo\w+)\s*\([^\n]*\)\s*\n\s*SCENE_MANAGER\s*:\s*(?:ShowBaseScene|RequestShowLeaderBaseScene)\s*\(")


def travel_functions():
    docs = audit_env.docs_file()
    names = set()
    if os.path.isfile(docs):
        for match in DOC_JUMP.finditer(open(docs, encoding="utf-8", errors="replace").read()):
            name, rest = match.group(1), match.group(2)
            if "*private*" in rest or NOT_TRAVEL.search(name):
                continue
            names.add(name)
    return names


def game_pairs():
    root = os.path.join(audit_env.esoui_dir(), "esoui")
    seen = set()
    for folder, _, files in os.walk(root):
        for name in files:
            if name.endswith(".lua"):
                text = open(os.path.join(folder, name), encoding="utf-8", errors="replace").read()
                seen.update(GAME_PAIR.findall(text))
    return seen


names = travel_functions()
if not names:
    print("TRAVEL CLOSES MENU CHECK FAILED: no JumpTo or FastTravelTo function found in %s" % audit_env.docs_file())
    sys.exit(1)
paired = game_pairs()
if not paired:
    print("TRAVEL CLOSES MENU CHECK FAILED: the game source no longer calls SCENE_MANAGER:ShowBaseScene() right after a jump. Read the new game code and update this check.")
    sys.exit(1)
call = re.compile(r"(?<![\w.:])(" + "|".join(sorted(names)) + r")\s*\(")

bad = []
checked = calls = 0
for project in sorted(os.listdir(ROOT)):
    if audit_env.only_targets() and project not in audit_env.targets():
        continue
    for folder, dirs, files in os.walk(os.path.join(ROOT, project)):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        for name in files:
            if not name.endswith(".lua"):
                continue
            path = os.path.join(folder, name)
            checked += 1
            code = lua_text.code_only(open(path, encoding="utf-8", errors="replace").read())
            found = None
            for match in call.finditer(code):
                if code[:match.start()].rstrip().endswith("function"):
                    continue
                calls += 1
                found = found if found is not None else lua_text.blocks(code)
                scope = lua_text.enclosing_function(code, match.start(), found)
                stop = scope[1] if scope else len(code)
                if not CLOSES.search(code, match.end(), stop):
                    bad.append("%s:%d  %s with no SCENE_MANAGER:ShowBaseScene() after it in the same function" % (path, lua_text.line_of(code, match.start()), match.group(1)))

if bad:
    print("TRAVEL CLOSES MENU CHECK FAILED: the game calls SCENE_MANAGER:ShowBaseScene() right after its jumps (directly after %s, and after the player jumps in ZO_SocialOptionsDialogGamepad:BuildTravelToPlayerOption). Left in a menu, the travel animation can't play and the player stays put." % ", ".join(sorted(paired)))
    for entry in bad:
        print("  " + entry)
    sys.exit(1)
print("TRAVEL CLOSES MENU CHECK OK: %d jump calls close the menu after them in %d Lua files (%d travel functions read from the documentation)" % (calls, checked, len(names)))
