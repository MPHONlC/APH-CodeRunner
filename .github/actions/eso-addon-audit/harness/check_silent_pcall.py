import glob
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env
import lua_text

ROOT = audit_env.projects_root()
CALL = re.compile(r"(?<![\w.:])(x?pcall)\s*\(")
REPORTS = re.compile(r"\b(d|df|error|assert|ZO_Alert|CHAT_ROUTER|CHAT_SYSTEM|LibDebugLogger|logger|Logger|Warn|Error|Report|Problem|Finish|KeepTrace|traceback|AddMessage|ShowBugReport)\b")
RUNS_OTHER_CODE = {os.path.join("APH-CodeRunner", "UTILS", "Sandbox.lua")}
WINDOW = 3
DISCARDED = re.compile(r"^\s*(x?pcall)\s*\(")


def main():
    projects = audit_env.targets() if audit_env.only_targets() else sorted(
        name for name in os.listdir(ROOT) if os.path.isdir(os.path.join(ROOT, name)))
    bad, checked = [], 0
    for project in projects:
        for path in sorted(glob.glob(os.path.join(ROOT, project, "**", "*.lua"), recursive=True)):
            if "/libs/" in path.lower():
                continue
            checked += 1
            rel = os.path.relpath(path, ROOT)
            raw = open(path, encoding="utf-8", errors="replace").read()
            code = lua_text.code_only(raw)
            lines = code.split("\n")
            shown = raw.split("\n")
            for match in CALL.finditer(code):
                number = lua_text.line_of(code, match.start())
                if rel in RUNS_OTHER_CODE:
                    continue
                line = lines[number - 1]
                after = "\n".join(lines[number:number + WINDOW])
                if not DISCARDED.match(line) and REPORTS.search(line[match.end():] + "\n" + after):
                    continue
                bad.append("%s:%d  %s  [%s result is never reported; let the error surface or report it]"
                           % (rel, number, shown[number - 1].strip()[:120], match.group(1)))
    if bad:
        print("SILENT PCALL CHECK FAILED: pcall/xpcall that swallows the error (ExoY, ESOUI 2026-12-08: errors must surface so they get reported and fixed)")
        for entry in bad:
            print("  " + entry)
        return 1
    print("SILENT PCALL CHECK OK: no error-swallowing pcall/xpcall in %d Lua files" % checked)
    return 0


if __name__ == "__main__":
    sys.exit(main())
