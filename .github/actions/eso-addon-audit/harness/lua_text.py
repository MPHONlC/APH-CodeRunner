import re

LONG_BRACKET = re.compile(r"\[(=*)\[")
WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
OPENERS = {"function", "if", "do", "repeat"}
CLOSERS = {"end", "until"}


def _blank(segment):
    return re.sub(r"[^\n]", " ", segment)


def code_only(text):
    out = []
    index, length = 0, len(text)
    while index < length:
        if text.startswith("--", index):
            long_open = LONG_BRACKET.match(text, index + 2)
            if long_open:
                close = "]" + long_open.group(1) + "]"
                end = text.find(close, long_open.end())
                end = length if end < 0 else end + len(close)
            else:
                end = text.find("\n", index)
                end = length if end < 0 else end
            out.append(_blank(text[index:end]))
            index = end
            continue
        long_open = LONG_BRACKET.match(text, index)
        if long_open:
            close = "]" + long_open.group(1) + "]"
            end = text.find(close, long_open.end())
            end = length if end < 0 else end + len(close)
            out.append(_blank(text[index:end]))
            index = end
            continue
        char = text[index]
        if char in "\"'":
            end = index + 1
            while end < length and text[end] != char and text[end] != "\n":
                end += 2 if text[end] == "\\" else 1
            closed = end < length and text[end] == char
            inner = text[index + 1:end]
            out.append(char + _blank(inner) + (char if closed else ""))
            index = end + 1 if closed else end
            continue
        out.append(char)
        index += 1
    return "".join(out)


def blocks(code):
    found, stack = [], []
    for match in WORD.finditer(code):
        before = code[match.start() - 1] if match.start() > 0 else ""
        if before in ".:":
            continue
        word = match.group(0)
        if word in OPENERS:
            stack.append((word, match.start()))
        elif word in CLOSERS and stack:
            kind, start = stack.pop()
            found.append((kind, start, match.end()))
    return found


def enclosing_function(code, position, found=None):
    best = None
    for kind, start, end in found if found is not None else blocks(code):
        if kind == "function" and start < position < end and (best is None or start > best[0]):
            best = (start, end)
    return best


def line_of(code, position):
    return code.count("\n", 0, position) + 1
