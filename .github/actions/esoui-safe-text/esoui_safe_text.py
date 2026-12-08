import argparse
import os
import re
import sys

DROP = {0xFEFF, 0x200B, 0x2060, 0x00AD, 0x200E, 0x200F}
LIMITS = {"esoui": None, "bethesda": 10000}
ENTITY = re.compile(r"&#(\d+);|&#x([0-9a-fA-F]+);|&(copy|reg|mdash|ndash|trade);")
NAMED = {"copy": "©", "reg": "®", "mdash": "—", "ndash": "–", "trade": "™"}


def decode_entities(text):
    def rep(m):
        if m.group(1):
            return chr(int(m.group(1)))
        if m.group(2):
            return chr(int(m.group(2), 16))
        return NAMED[m.group(3)]
    return ENTITY.sub(rep, text)


def convert(text, target):
    text = decode_entities(text)
    if target == "bethesda":
        return "".join(ch for ch in text if ord(ch) not in DROP)
    out = []
    for ch in text:
        code = ord(ch)
        if code in DROP:
            continue
        if code == 0xA0:
            out.append(" ")
        elif code < 128 or 0xA0 < code <= 0xFF:
            out.append(ch)
        else:
            out.append("&#%d;" % code)
    return "".join(out)


MARGIN = 100


def measured(text):
    return len(text) + text.count("\n")


def esoui_page():
    workflow = os.path.join(".github", "workflows", "esoui-release.yml")
    if not os.path.exists(workflow):
        return ""
    addon_id = ""
    seen = False
    for line in open(workflow, encoding="utf-8"):
        if re.match(r"^\s*id: dry_run_step\s*$", line):
            seen = True
        m = re.match(r"^\s*addon_id:\s*['\"]?(\d+)['\"]?\s*$", line)
        if seen and m:
            addon_id = m.group(1)
            break
    if not addon_id:
        return ""
    for name in ("README.md", "README_BBCODE.txt", "README_COMMONMARK.txt"):
        if os.path.exists(name):
            m = re.search(r"https://www\.esoui\.com/downloads/info%s-[^\s\"'<>()\[\]#]+\.html" % addon_id, open(name, encoding="utf-8", errors="replace").read())
            if m:
                return m.group(0)
    return "https://www.esoui.com/downloads/info%s.html" % addon_id


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-dir", default="esoui-upload-text")
    parser.add_argument("--target", choices=sorted(LIMITS), default="esoui")
    parser.add_argument("files", nargs="+")
    args = parser.parse_args()
    os.makedirs(args.out_dir, exist_ok=True)
    encoding = "latin-1" if args.target == "esoui" else "utf-8"
    failed = False
    for path in args.files:
        with open(path, encoding="utf-8-sig") as f:
            text = f.read()
        safe = convert(text, args.target)
        limit = LIMITS[args.target]
        if limit and measured(safe) > limit:
            page = esoui_page()
            more = "\n\nFull changelog: %s#changelog\n" % page if page else "\n\nThe full changelog is on the add-on's ESOUI page.\n"
            kept = []
            size = measured(more)
            for line in safe.split("\n"):
                if size + len(line) + 2 > limit - MARGIN:
                    break
                kept.append(line)
                size += len(line) + 2
            original = measured(safe)
            safe = "\n".join(kept).rstrip() + more
            print("::warning file=%s::%s was %d characters after conversion; %s takes at most %d, so it was cut to %d with a link to the full changelog (line breaks count as two characters)" % (path, path, original, args.target, limit, measured(safe)))
        target = os.path.join(args.out_dir, os.path.basename(path))
        with open(target, "w", encoding=encoding, newline="") as f:
            f.write(safe)
        print("%s -> %s (%s, %d characters)" % (path, target, encoding, len(safe)))
        if limit and measured(safe) > limit:
            print("::error file=%s::%s is still %d characters after cutting; %s takes at most %d" % (path, path, len(safe), args.target, limit))
            failed = True
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
