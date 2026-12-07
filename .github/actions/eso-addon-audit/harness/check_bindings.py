import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env

HERE = os.path.dirname(os.path.abspath(__file__))
PROJECTS = audit_env.projects_root()
TARGETS = audit_env.targets()
ALWAYS_ON = {"SI_KEYBINDINGS_LAYER_GENERAL", "SI_KEYBINDINGS_LAYER_USER_INTERFACE_SHORTCUTS"}
DIALOG_OWNED = {"LibAPH_GamepadList": "LibAPH.GamepadListPress(", "LibAPH_TextEntry": "LibAPH.AcceptSuggestionPress("}
LIBAPH_GUARD = "(LibAPH.IsDialogOnScreen or ZO_Dialogs_IsShowingDialog)()"
HELPER_GUARD = re.compile(r"^\s*if\s+([A-Za-z_][\w\.]*)\(\)\s+then\s+return\s+false\s+end\b")


def helper_checks_dialogs(project_folder, name):
    member = re.escape(name.split(".")[-1])
    owner = r"(?:[A-Za-z_]\w*\.)*" if "." in name else ""
    definition = re.compile(r"(?:^|\n)(?:local\s+)?(?:function\s+%s%s\s*\(\s*\)|%s%s\s*=\s*function\s*\(\s*\))(.*?)\nend\b" % (owner, member, owner, member), re.S)
    for root, _dirs, files in os.walk(project_folder):
        for file_name in files:
            if not file_name.endswith(".lua"):
                continue
            found = definition.search(open(os.path.join(root, file_name), encoding="utf-8", errors="replace").read())
            if found and "ZO_Dialogs_IsShowingDialog" in found.group(1):
                return True
    return False


def binding_files():
    for target in TARGETS:
        for root, _dirs, files in os.walk(os.path.join(PROJECTS, target)):
            for name in files:
                if name.lower() == "bindings.xml":
                    yield os.path.join(root, name)


def main():
    problems = []
    for path in binding_files():
        text = open(path, encoding="utf-8", errors="replace").read()
        project_folder = os.path.dirname(path)
        for layer in re.finditer(r'<Layer\s+name="([^"]+)"(.*?)</Layer>', text, re.S):
            if not layer.group(1).startswith("SI_KEYBINDINGS_LAYER_"):
                owner = DIALOG_OWNED.get(layer.group(1))
                for down in re.finditer(r'<Down>(.*?)</Down>', layer.group(2), re.S):
                    if owner:
                        if not down.group(1).strip().startswith("return " + owner):
                            problems.append("%s: %s is pushed only while a LibAPH list dialog is on screen, so every key must go straight to %s... (%s)"
                                            % (os.path.relpath(path, PROJECTS), layer.group(1), owner, down.group(1).strip()[:60]))
                        continue
                    if LIBAPH_GUARD in down.group(1):
                        continue
                    helper = HELPER_GUARD.match(down.group(1))
                    if helper and helper_checks_dialogs(project_folder, helper.group(1)):
                        continue
                    problems.append("%s: a key in %s does not give way to dialogs, so while it is active a text field cannot be selected or typed in; start it with: if (LibAPH.IsDialogOnScreen or ZO_Dialogs_IsShowingDialog)() then return false end, or, when LibAPH is optional, with a call to the add-on's own function that falls back to ZO_Dialogs_IsShowingDialog (%s)"
                                    % (os.path.relpath(path, PROJECTS), layer.group(1), down.group(1).strip()[:60]))
            if layer.group(1) not in ALWAYS_ON:
                continue
            for action in re.finditer(r'<Action\s+name="([^"]+)"[^>]*inheritsBindFrom="([^"]+)"', layer.group(2)):
                problems.append("%s: %s inherits %s inside %s, so it shadows the game's own use of that key everywhere"
                                % (os.path.relpath(path, PROJECTS), action.group(1), action.group(2), layer.group(1)))

    if problems:
        print("BINDINGS CHECK FAILED:")
        for line in problems:
            print("  " + line)
        return 1
    print("BINDINGS CHECK OK: no inherited UI shortcut sits in an always-on layer, and every key in an add-on's own layer gives way to dialogs, through LibAPH or the add-on's own check (LibAPH_GamepadList and LibAPH_TextEntry belong to LibAPH's own dialogs)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
