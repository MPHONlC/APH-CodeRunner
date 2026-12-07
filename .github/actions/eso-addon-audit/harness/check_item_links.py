import glob
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env

ROOT = audit_env.projects_root()
STRING = re.compile(r'"((?:[^"\\\n]|\\.)*)"|\'((?:[^\'\\\n]|\\.)*)\'')
LINK_PREFIX = re.compile(r'^\^?\|H.{0,8}?item:?$')
LINK_PATTERN = re.compile(r'^\^?\|H.{0,8}?item:.*%')
HOOK = re.compile(r'\b(ZO_PreHook|ZO_PostHook|SecurePostHook|ZO_PreHookHandler|ZO_PostHookHandler)\s*\(([^)]*)')
ROW_HOVER = re.compile(r'ZO_ComboBoxDropdown_Keyboard\s*,\s*["\']OnEntryMouse(Enter|Exit)["\']|["\']ZO_Menu_(EnterItem|ExitItem)["\']')


def code_part(line):
    quote, i = None, 0
    while i < len(line):
        c = line[i]
        if quote:
            if c == "\\":
                i += 1
            elif c == quote:
                quote = None
        elif c in "\"'":
            quote = c
        elif line.startswith("--", i):
            return line[:i]
        i += 1
    return line


bad, checked = [], 0
for project in audit_env.targets():
    for path in sorted(glob.glob(os.path.join(ROOT, project, "**", "*.lua"), recursive=True)):
        if "/tests/" in path.replace(os.sep, "/"):
            continue
        checked += 1
        name = os.path.relpath(path, ROOT)
        for index, line in enumerate(open(path, encoding="utf-8", errors="replace").read().splitlines()):
            code = code_part(line)
            for found in STRING.finditer(code):
                text = found.group(1) if found.group(1) is not None else found.group(2)
                if LINK_PREFIX.match(text):
                    bad.append("%s:%d: \"%s\" matches an item link by its prefix by hand; use GetLinkType(link) == LINK_TYPE_ITEM, which knows every link style"
                               % (name, index + 1, text))
                elif LINK_PATTERN.match(text):
                    bad.append("%s:%d: \"%s\" reads an item link with a hand-written pattern; use GetLinkType and GetItemLinkItemId (or another GetItemLink* call)"
                               % (name, index + 1, text))
            for hook in HOOK.finditer(code):
                if ROW_HOVER.search(hook.group(2)):
                    bad.append("%s:%d: %s on a dropdown or menu row's mouse-over adds tooltips behind the menu's back; put text in choicesTooltips, and item tooltips wait for LibAddonMenu's own tooltip callback"
                               % (name, index + 1, hook.group(1)))

if bad:
    print("ITEM LINKS CHECK FAILED: item links are matched by hand or dropdown tooltips come from a hook")
    for entry in bad:
        print("  " + entry)
    sys.exit(1)
print("ITEM LINKS CHECK OK: no item link in %d Lua files is matched by hand, and no dropdown tooltip comes from a hook" % checked)
