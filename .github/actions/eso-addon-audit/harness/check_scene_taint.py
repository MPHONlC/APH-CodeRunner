import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env

ANIMATED_ROOTS = {"ZO_AnimatedSceneFragment", "ZO_HUDFadeSceneFragment", "ZO_CustomAnimationSceneFragment", "ZO_ConveyorSceneFragment"}
SUBCLASS = re.compile(r"^\s*(ZO_\w+)\s*=\s*(ZO_\w+):(?:Multi)?Subclass\(", re.M)
SCENE_OBJECTS = r"SCENE_MANAGER|ZO_SceneManager\w*|ZO_Scene|ZO_RemoteScene\w*|ZO_SceneFragment|ZO_SimpleSceneFragment|MAIN_MENU_GAMEPAD|MAIN_MENU_KEYBOARD|MAIN_MENU_MANAGER|ZO_MainMenu\w*|ZO_MapPin"
HOOK = re.compile(r"\b(?:ZO_PreHook|ZO_PostHook|SecurePostHook|ZO_PreHookHandler|ZO_PostHookHandler)\s*\(\s*(" + SCENE_OBJECTS + r")\b")
REPLACED = re.compile(r"(?:^|\s)function\s+(" + SCENE_OBJECTS + r")[.:]\w+|^\s*(" + SCENE_OBJECTS + r")\.\w+\s*=[^=]")


def animated_classes():
    classes = set(ANIMATED_ROOTS)
    parents = {}
    source = os.path.join(audit_env.esoui_dir(), "esoui")
    for folder, _, names in os.walk(source):
        for name in names:
            if name.endswith(".lua"):
                text = open(os.path.join(folder, name), encoding="utf-8", errors="replace").read()
                for child, parent in SUBCLASS.findall(text):
                    parents[child] = parent
    changed = True
    while changed:
        changed = False
        for child, parent in parents.items():
            if parent in classes and child not in classes:
                classes.add(child)
                changed = True
    return classes


ROOT = audit_env.projects_root()
classes = animated_classes()
CREATED = re.compile(r"\b(" + "|".join(sorted(classes)) + r")\s*[:.]\s*(?:New|Subclass|MultiSubclass)\s*\(")
bad = []
checked = 0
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
            for index, line in enumerate(open(path, encoding="utf-8", errors="replace").read().split("\n")):
                code = line.split("--", 1)[0]
                match = CREATED.search(code)
                if match:
                    bad.append("%s:%d  %s runs its OnHidden from an add-on made animation handler; use ZO_SimpleSceneFragment or LibAPH.CreateStickyFragment" % (path, index + 1, match.group(1)))
                match = HOOK.search(code)
                if match:
                    bad.append("%s:%d  hook on %s; use a registered callback such as SceneStateChanged or GetMainList():RegisterCallback" % (path, index + 1, match.group(1)))
                match = REPLACED.search(code)
                if match:
                    bad.append("%s:%d  replaces a method on %s" % (path, index + 1, match.group(1) or match.group(2)))

if bad:
    print("SCENE TAINT CHECK FAILED: these can make the game's next private call run from add-on code (the QuerySkuCatalog trace).")
    for entry in bad:
        print("  " + entry)
    sys.exit(1)
print("SCENE TAINT CHECK OK: no animated fragment, scene hook or replaced scene method in %d Lua files (%d animated classes known)" % (checked, len(classes)))
