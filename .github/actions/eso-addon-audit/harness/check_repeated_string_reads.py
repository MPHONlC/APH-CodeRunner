import glob
import os
import re
import sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env

ROOT = audit_env.projects_root()
METHODS = "sub|lower|upper|match|find|gmatch|gsub|byte|len|format|rep|reverse"
METHOD_CALL = re.compile(r'(?<![\w.\]])([A-Za-z_]\w*(?:\s*\.\s*[A-Za-z_]\w*|\s*\[[^\[\]]*\])*)\s*:\s*(%s)\s*\(' % METHODS)
FUNCTION_CALL = re.compile(r'(?<![\w.:])(string\s*\.\s*(?:%s)|zo_strlower|zo_strupper|zo_strsub|zo_strlen|zo_strfind|zo_plainstrfind|zo_strformat)\s*\(' % METHODS)
LONG_OPEN = re.compile(r'\[(=*)\[')
CONTINUES_AFTER = re.compile(r'(\band|\bor|\bnot|[(,{=<>~+\-*/%^]|\.\.)\s*$')
MAX_LINES = 12
CONTINUES_BEFORE = re.compile(r'^\s*(and\b|or\b|\)|\.\.|==|~=)')


def strip_comments(text):
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                j += 2 if text[j] == "\\" else 1
            out.append(text[i:j + 1])
            i = j + 1
        elif text.startswith("--", i):
            long = LONG_OPEN.match(text, i + 2)
            if long:
                end = text.find("]" + long.group(1) + "]", i)
                block = text[i:end if end >= 0 else n]
                out.append("\n" * block.count("\n"))
                i = (end + len(long.group(1)) + 2) if end >= 0 else n
            else:
                j = text.find("\n", i)
                i = j if j >= 0 else n
        elif c == "[" and LONG_OPEN.match(text, i):
            long = LONG_OPEN.match(text, i)
            end = text.find("]" + long.group(1) + "]", i)
            end = (end + len(long.group(1)) + 2) if end >= 0 else n
            out.append(text[i:end])
            i = end
        else:
            out.append(c)
            i += 1
    return "".join(out)


def call_args(text, start):
    depth, i, n = 0, start, len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c:
                j += 2 if text[j] == "\\" else 1
            i = j + 1
            continue
        if c == "(":
            depth += 1
        elif c == ")":
            depth -= 1
            if depth == 0:
                return text[start + 1:i]
        i += 1
    return None


def masked(text):
    out, i, n = list(text), 0, len(text)
    while i < n:
        c = text[i]
        if c in "\"'":
            j = i + 1
            while j < n and text[j] != c and text[j] != "\n":
                out[j] = "#"
                if text[j] == "\\" and j + 1 < n:
                    out[j + 1] = "#"
                    j += 2
                else:
                    j += 1
            i = j + 1
        else:
            i += 1
    return "".join(out)


def statements(lines):
    group, first = [], 0
    for index, line in enumerate(lines):
        if not group:
            first = index
        group.append(line)
        following = lines[index + 1] if index + 1 < len(lines) else ""
        if len(group) < MAX_LINES and (CONTINUES_AFTER.search(line) or CONTINUES_BEFORE.match(following)):
            continue
        yield first, " ".join(group)
        group = []
    if group:
        yield first, " ".join(group)


def repeats(statement):
    seen, hidden = {}, masked(statement)
    for pattern, method in ((METHOD_CALL, True), (FUNCTION_CALL, False)):
        for found in pattern.finditer(hidden):
            args = call_args(statement, found.end() - 1)
            if args is None:
                continue
            if method:
                key = "%s:%s(%s)" % (re.sub(r'\s+', '', found.group(1)), found.group(2), re.sub(r'\s+', ' ', args.strip()))
            else:
                key = "%s(%s)" % (re.sub(r'\s+', '', found.group(1)), re.sub(r'\s+', ' ', args.strip()))
            seen[key] = seen.get(key, 0) + 1
    return [key for key, count in seen.items() if count > 1]


bad, checked = [], 0
for project in audit_env.targets():
    for path in sorted(glob.glob(os.path.join(ROOT, project, "**", "*.lua"), recursive=True)):
        if "/tests/" in path.replace(os.sep, "/"):
            continue
        checked += 1
        lines = strip_comments(open(path, encoding="utf-8", errors="replace").read()).splitlines()
        for first, statement in statements(lines):
            for key in repeats(statement):
                bad.append("%s:%d: %s runs twice in one statement; read it once into a local, then compare it against a lookup table or use one pattern"
                           % (os.path.relpath(path, ROOT), first + 1, key))

if bad:
    print("REPEATED STRING READS CHECK FAILED: the same string call on the same value runs more than once in one statement")
    for entry in bad:
        print("  " + entry)
    sys.exit(1)
print("REPEATED STRING READS CHECK OK: no statement in %d Lua files runs the same string call on the same value twice" % checked)
