import os, re, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import audit_env
import lua_text

ROOT = audit_env.projects_root()
HOOK = re.compile(r"(?<![\w.:])(ZO_PreHook|ZO_PostHook|SecurePostHook|ZO_PreHookHandler|ZO_PostHookHandler)\s*\(")
HANDLER_HOOKS = {"ZO_PreHookHandler", "ZO_PostHookHandler"}
NAMED = [
    (re.compile(r"\blocal\s+function\s+([A-Za-z_]\w*)\s*\($"), True),
    (re.compile(r"\blocal\s+([A-Za-z_]\w*)\s*=\s*function\s*\($"), True),
    (re.compile(r"\bfunction\s+([A-Za-z_][\w.:]*)\s*\($"), False),
    (re.compile(r"(?<![\w.:])([A-Za-z_][\w.]*)\s*=\s*function\s*\($"), False),
]
RUNS_ONCE_PER_CALL = {"call_optional", "CallOptional", "pcall", "xpcall", "zo_callLater", "RunInitStages", "InitOnFirstShow"}
FRESH = re.compile(r"CreateControl\w*\s*\(|:\s*New\s*\(|CreateTopLevelWindow\s*\(|:\s*AcquireObject\s*\(")
MAX_DEPTH = 8


def squeeze(text):
    return re.sub(r"\s+", "", text)


class Source:
    def __init__(self, path):
        self.path = path
        self.raw = open(path, encoding="utf-8", errors="replace").read()
        self.code = lua_text.code_only(self.raw)
        self.funcs = sorted((start, end) for kind, start, end in lua_text.blocks(self.code) if kind == "function")

    def chain(self, position):
        return sorted(((s, e) for s, e in self.funcs if s < position < e), reverse=True)

    def name_of(self, start):
        after = self.code[start:start + 200]
        paren = after.find("(")
        if paren < 0:
            return None, False
        text = self.code[max(0, start - 200):start] + after[:paren + 1]
        for pattern, local in NAMED:
            match = pattern.search(text)
            if match:
                return match.group(1).replace(":", "."), local
        return None, False

    def open_call(self, position):
        parens = braces = 0
        index = position - 1
        while index >= 0:
            char = self.code[index]
            if char == ")":
                parens += 1
            elif char == "(":
                if parens == 0:
                    match = re.search(r"([A-Za-z_][\w.:]*)\s*$", self.code[:index])
                    return (match.group(1) if match else None), index
                parens -= 1
            elif char == "}":
                braces += 1
            elif char == "{" and braces:
                braces -= 1
            index -= 1
        return None, -1


def guarded(src, start, position):
    body = src.code[start:position]
    names = set()
    for match in re.finditer(r"\bif\s+([^\n]*?)\s+then\s+return\b", body):
        names.update(re.findall(r"[A-Za-z_][\w.\[\]\"']*", match.group(1)))
    for match in re.finditer(r"\bif\s+not\s+([A-Za-z_][\w.\[\]\"']*)\s+then\b", body):
        names.add(match.group(1))
    names -= {"not", "and", "or", "nil", "true", "false", "then", "return"}
    end = next((e for s, e in src.funcs if s == start), len(src.code))
    whole = src.code[start:end]
    return any(re.search(r"(?<![\w.])%s\s*=(?!=)" % re.escape(name), whole) for name in names)


def fresh_target(src, start, position, call_end):
    arg = re.match(r"\s*([A-Za-z_][\w.]*)", src.code[call_end:])
    if not arg:
        return False
    body = src.code[start:position]
    return re.search(r"(?<![\w.])%s\s*=\s*[^\n]*(%s)" % (re.escape(arg.group(1)), FRESH.pattern), body) is not None


def checks_own_name(src, start, end):
    body = src.code[start:end]
    if re.search(r"UnregisterForEvent\s*\([^)]*EVENT_ADD_ON_LOADED", body):
        return True
    params = re.match(r"[^(]*\(([^)]*)\)", body)
    names = [p.strip() for p in params.group(1).split(",")] if params else []
    for name in names[1:]:
        if re.match(r"^[A-Za-z_]\w*$", name) and re.search(r"(?<![\w.])%s\s*[~=]=|[~=]=\s*%s(?![\w.])" % (re.escape(name), re.escape(name)), body):
            return True
    return False


class Project:
    def __init__(self, sources):
        self.sources = sources
        self.memo = {}

    def references(self, name, local, home):
        pattern = re.compile(r"(?<![\w])%s\b" % r"[.:]".join(re.escape(part) for part in name.split(".")))
        refs = []
        for src in ([home] if local else self.sources):
            for match in pattern.finditer(src.code):
                before = src.code[max(0, match.start() - 60):match.start()]
                if re.search(r"\bfunction\s+[\w.:]*$", before) or re.search(r"\blocal\s+$", before):
                    continue
                after = src.code[match.end():match.end() + 3].lstrip()
                if after.startswith("=") and not after.startswith("=="):
                    continue
                refs.append((src, match.start(), match.end()))
        return refs

    def once_at(self, src, position, depth, why):
        chain = src.chain(position)
        if not chain:
            return True
        if any(guarded(src, s, position) for s, _ in chain):
            return True
        start, end = chain[0]
        key = (src.path, start)
        if key in self.memo:
            return self.memo[key]
        if depth >= MAX_DEPTH:
            why.append("calls nest deeper than %d" % MAX_DEPTH)
            return False
        self.memo[key] = True
        result = self.function_once(src, start, end, depth, why)
        self.memo[key] = result
        return result

    def passed_once(self, call_src, callee, at, arg_pos, fn_src, fn_start, fn_end, depth, why, label):
        short = re.split(r"[.:]", callee)[-1]
        if short == "RegisterForEvent":
            match = re.match(r"\s*(.+?)\s*,\s*(EVENT_\w+)\s*,\s*$", call_src.raw[at + 1:arg_pos], re.S)
            if match:
                namespace, event = squeeze(match.group(1)), match.group(2)
                if event == "EVENT_ADD_ON_LOADED":
                    if checks_own_name(fn_src, fn_start, fn_end):
                        return True
                    why.append("%s is registered for EVENT_ADD_ON_LOADED without checking the add-on name or unregistering, so it runs once for every add-on that loads" % label)
                    return False
                for unregister in re.finditer(r"UnregisterForEvent\s*\(\s*(.+?)\s*,\s*(EVENT_\w+)\s*\)", fn_src.raw[fn_start:fn_end]):
                    if squeeze(unregister.group(1)) == namespace and unregister.group(2) == event:
                        return self.once_at(call_src, at, depth + 1, why)
            why.append("%s is registered for an event that fires again" % label)
            return False
        if short in RUNS_ONCE_PER_CALL:
            return self.once_at(call_src, at, depth + 1, why)
        why.append("%s is passed to %s" % (label, callee))
        return False

    def function_once(self, src, start, end, depth, why):
        name, local = src.name_of(start)
        if not name:
            callee, at = src.open_call(start)
            if callee:
                return self.passed_once(src, callee, at, start, src, start, end, depth, why, "the function")
            why.append("an unnamed function stored as a value")
            return False
        refs = [r for r in self.references(name, local, src) if not (r[0] is src and start <= r[1] < end)]
        for ref_src, ref_start, ref_end in refs:
            if ref_src.code[ref_end:ref_end + 2].lstrip().startswith("("):
                if not self.once_at(ref_src, ref_start, depth + 1, why):
                    why.append("%s is called from code that runs again" % name)
                    return False
                continue
            callee, at = ref_src.open_call(ref_start)
            if not callee:
                why.append("%s is stored as a value" % name)
                return False
            if not self.passed_once(ref_src, callee, at, ref_start, src, start, end, depth, why, name):
                return False
        return True


def scan(folder):
    sources = []
    for path_folder, dirs, names in os.walk(folder):
        dirs[:] = [d for d in dirs if d not in (".git", "__pycache__")]
        sources.extend(Source(os.path.join(path_folder, n)) for n in names if n.endswith(".lua"))
    project = Project(sources)
    hits, count = [], 0
    for src in sources:
        for match in HOOK.finditer(src.code):
            if re.search(r"\b(local|function)\s+$", src.code[max(0, match.start() - 20):match.start()]):
                continue
            count += 1
            chain = src.chain(match.start())
            if not chain:
                continue
            if match.group(1) in HANDLER_HOOKS and fresh_target(src, chain[0][0], match.start(), match.end()):
                continue
            why = []
            if project.once_at(src, match.start(), 0, why):
                continue
            hits.append("%s:%d  %s runs inside code that can run more than once (%s); each run wraps the target again. Hook once at load, or guard it with a flag set on the first run" % (
                src.path, lua_text.line_of(src.code, match.start()), match.group(1), "; ".join(dict.fromkeys(why)) or "no once-guard found"))
    return hits, count


if __name__ == "__main__":
    bad, total = [], 0
    for project in sorted(os.listdir(ROOT)):
        folder = os.path.join(ROOT, project)
        if not os.path.isdir(folder) or project.startswith((".", "#")):
            continue
        if audit_env.only_targets() and project not in audit_env.targets():
            continue
        hits, count = scan(folder)
        bad.extend(hits)
        total += count
    if bad:
        print("HOOK ONCE CHECK FAILED: ZO_PreHook, ZO_PostHook, SecurePostHook and the handler hooks wrap the current function in a new one. Run twice, they wrap the wrapper, and after 128 wraps every call fails with \"C stack overflow: too many (128) nested C function calls\" in PostHookFunction (ESOUI forum, \"C stack overflow\", 2026-11-22).")
        for entry in bad:
            print("  " + entry)
        sys.exit(1)
    print("HOOK ONCE CHECK OK: %d hook calls run once per load (at file level, from an EVENT_ADD_ON_LOADED handler that checks its add-on name, from a one-shot event handler, on a control made in the same function, or behind a once-guard)" % total)
