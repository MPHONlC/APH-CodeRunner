import re
import sys
import argparse
from datetime import datetime

VERB_COLORS = [
    (re.compile(r'^(Added|Introduced)\b'), 'Lime', True),
    (re.compile(r'^(Implemented)\b'), '#4CAF50', False),
    (re.compile(r'^(Improved)\b'), '#00BFFF', False),
    (re.compile(r'^(Updated)\b'), '#1E90FF', False),
    (re.compile(r'^(Optimized|Increased|Changed)\b'), '#00FFFF', False),
    (re.compile(r'^(Fixed|Adjusted)\b'), '#FF6347', True),
    (re.compile(r'^(Removed)\b'), '#FF4500', True),
    (re.compile(r'^(New)\b'), 'Lime', True),
    (re.compile(r'^(Now)\b'), '#1E90FF', False),
]

SLASH_COMMAND_RE = re.compile(r'/[A-Za-z][A-Za-z0-9_]*')
BBCODE_SLASH_COMMAND_RE = re.compile(r'(?<![\w/.])/[A-Za-z][A-Za-z0-9_]*')
MEMORY_UNIT_RE = re.compile(r'\b\d+(?:\.\d+)?\s?(?:KB|MB|GB|TB)\b')
PLATFORM_NAME_RE = re.compile(r'\b(PC|Console|console|Xbox|PlayStation|PS5|PS4|Steam Deck)\b')
TIME_NUMBER_RE = re.compile(r'\b\d+(?:\.\d+)?\s?(?:ms|seconds?|minutes?|hours?|s)\b|\b\d+(?:\.\d+)?%')
PARENTHETICAL_RE = re.compile(r'\([^()]*\)')
GENERIC_LIBRARY_RE = re.compile(r'\bLib[A-Z]\w*')
HANDLE_RE = re.compile(r'@[A-Za-z][A-Za-z0-9_]*')
NOUN_PHRASE_STOP_RE = re.compile(r'\s-\s|,|:|\(|\.$|\.\s|(?<![\w-])(?:to|on|in|for|of|with|across)\b')


def load_terms(entries, path):
    terms = []
    for entry in entries:
        if ':' in entry:
            term, color = entry.rsplit(':', 1)
            terms.append((term.strip(), color.strip()))
        else:
            terms.append((entry.strip(), None))

    if path:
        try:
            with open(path) as f:
                for line in f:
                    line = line.strip()
                    if not line or line.startswith('#'):
                        continue
                    if ':' in line:
                        term, color = line.rsplit(':', 1)
                        terms.append((term.strip(), color.strip()))
                    else:
                        terms.append((line.strip(), None))
        except FileNotFoundError:
            pass

    return sorted(terms, key=lambda t: len(t[0]), reverse=True)


def find_noun_phrase_span(text, start):
    pos = start
    m = re.match(r'\s*(a|an|the)\s+', text[pos:], re.IGNORECASE)
    if m:
        pos += m.end()
    else:
        m2 = re.match(r'\s+', text[pos:])
        if m2:
            pos += m2.end()
    rest = text[pos:]
    stop = NOUN_PHRASE_STOP_RE.search(rest)
    end = pos + (stop.start() if stop else len(rest))
    while end > pos and text[end - 1] == ' ':
        end -= 1
    return (pos, end) if end > pos else None


def _resolve_overlaps(spans):
    spans = sorted(spans, key=lambda s: (s[0], -(s[1] - s[0])))
    accepted = []
    last_end = -1
    for s in spans:
        if s[0] >= last_end:
            accepted.append(s)
            last_end = s[1]
    return accepted


def _apply_spans(text, spans):
    out = []
    pos = 0
    for start, end, open_tag, close_tag in spans:
        out.append(text[pos:start])
        out.append(open_tag + text[start:end] + close_tag)
        pos = end
    out.append(text[pos:])
    return ''.join(out)


MONTHS = ['January', 'February', 'March', 'April', 'May', 'June', 'July', 'August', 'September', 'October', 'November', 'December']
HEADER_RE = re.compile(r'^(?:Version:[ \t]*|###[ \t]+Version[ \t]+)(\S+)(?:[ \t]*\(([^)]*)\))?(?:[ \t]*\[[ \t]*([^\]]*?)[ \t]*\])?[ \t]*$')
HEADER_START_RE = re.compile(r'^(?:Version:[ \t]*\S|###[ \t]+Version[ \t]+\S)')
SECTION_RE = re.compile(r'^\*[ \t]+\*\*(.+?)\*\*[ \t]*$')
BULLET_RE = re.compile(r'^[ \t]*[-*][ \t]+(.*)$')


def calver_iso(version):
    cv = re.fullmatch(r'(\d{4})\.(\d{2})\.(\d{2})(?:\.\d{2}){2}', version)
    return f'{cv.group(1)}-{cv.group(2)}-{cv.group(3)}' if cv else None


def long_date(iso_date):
    d = datetime.strptime(iso_date, '%Y-%m-%d')
    suffix = 'th' if 11 <= d.day % 100 <= 13 else {1: 'st', 2: 'nd', 3: 'rd'}.get(d.day % 10, 'th')
    return f'{MONTHS[d.month - 1]} {d.day}{suffix} {d.year}'


def iso_from_long(text):
    m = re.fullmatch(r'([A-Za-z]+)\s+(\d{1,2})(?:st|nd|rd|th)?,?\s+(\d{4})', text.strip())
    if not m or m.group(1).capitalize() not in MONTHS:
        return None
    return f'{m.group(3)}-{MONTHS.index(m.group(1).capitalize()) + 1:02d}-{int(m.group(2)):02d}'


def read_header(line):
    m = HEADER_RE.match(line)
    if not m:
        return None
    version, note, when = m.group(1), m.group(2), m.group(3)
    date = calver_iso(version)
    if date is None and when:
        date = iso_from_long(when)
    if date is None and note and note.strip():
        date = note.strip()
    return version, date, note, when


def uses_heading_style(text):
    return re.search(r'^###[ \t]+Version[ \t]+\S', text, re.M) is not None


def format_header(version, date=None, note=None):
    iso = calver_iso(version) or date
    line = f'### Version {version}'
    if note:
        line += f' ({note})'
    if iso:
        line += f' [ {long_date(iso)} ]'
    return line


def format_section(name):
    return f'*   **{name}:**'


def format_bullet(text, in_section=True):
    return ('    *   ' if in_section else '*   ') + text


def section_name(line):
    m = SECTION_RE.match(line)
    if m:
        name = m.group(1).strip()
        return name[:-1].rstrip() if name.endswith(':') else name
    if line.strip() and not BULLET_RE.match(line) and not HEADER_START_RE.match(line):
        return line.strip()
    return None


def bullet_text(line):
    if SECTION_RE.match(line):
        return None
    m = BULLET_RE.match(line)
    return m.group(1).strip() if m else None


def parse_changelog_md(text, version):
    lines = text.splitlines()
    start = None
    date = None
    for i, line in enumerate(lines):
        header = read_header(line)
        if header and header[0] == version and header[1]:
            start = i
            date = header[1]
            break
    if start is None:
        return None

    i = start + 1
    if i < len(lines) and set(lines[i].strip()) <= {'-'} and lines[i].strip():
        i += 1
    while i < len(lines) and not lines[i].strip():
        i += 1

    sections = []
    current_name = None
    current_bullets = []
    while i < len(lines):
        line = lines[i]
        if HEADER_START_RE.match(line):
            break
        if not line.strip():
            i += 1
            continue
        bullet = bullet_text(line)
        if bullet is not None:
            if current_name is None:
                current_name = ''
            current_bullets.append(bullet)
        else:
            if current_name is not None:
                sections.append((current_name, current_bullets))
            current_name = section_name(line)
            current_bullets = []
        i += 1
    if current_name is not None:
        sections.append((current_name, current_bullets))

    return date, sections


def to_mdy(iso_date):
    return datetime.strptime(iso_date, '%Y-%m-%d').strftime('%m/%d/%Y')


def outer_paren_spans(text):
    spans, depth, start = [], 0, 0
    for i, ch in enumerate(text):
        if ch == '(':
            if depth == 0:
                start = i
            depth += 1
        elif ch == ')' and depth:
            depth -= 1
            if depth == 0:
                spans.append((start, i + 1))
    return spans


def colorize_bbcode_bullet(bullet, libraries, terms):
    text = bullet

    paren_spans = outer_paren_spans(text)

    def inside_any_paren(start, end):
        return any(ps <= start and end <= pe for ps, pe in paren_spans)

    entity_spans = []
    verb_end = None
    verb_color = None
    guessable_verb = False
    for pattern, color, guessable in VERB_COLORS:
        m = pattern.match(text)
        if m:
            entity_spans.append((m.start(1), m.end(1), f'[COLOR="{color}"]', '[/COLOR]'))
            verb_end = m.end(1)
            verb_color = color
            guessable_verb = guessable
            break

    for term, term_color in terms:
        for m in re.finditer(r'\b' + re.escape(term) + r'\b', text):
            resolved_color = term_color or verb_color or 'Lime'
            entity_spans.append((m.start(), m.end(), f'[COLOR="{resolved_color}"]', '[/COLOR]'))

    for lib in sorted(libraries, key=len, reverse=True):
        for m in re.finditer(r'\b' + re.escape(lib) + r'\b', text):
            entity_spans.append((m.start(), m.end(), '[COLOR="#FF69B4"]', '[/COLOR]'))

    for m in GENERIC_LIBRARY_RE.finditer(text):
        entity_spans.append((m.start(), m.end(), '[COLOR="#FF69B4"]', '[/COLOR]'))

    for m in HANDLE_RE.finditer(text):
        entity_spans.append((m.start(), m.end(), '[COLOR="#FF69B4"]', '[/COLOR]'))

    for m in BBCODE_SLASH_COMMAND_RE.finditer(text):
        entity_spans.append((m.start(), m.end(), '[COLOR="#00FFFF"]', '[/COLOR]'))

    for m in MEMORY_UNIT_RE.finditer(text):
        entity_spans.append((m.start(), m.end(), '[COLOR="Orange"]', '[/COLOR]'))

    for m in TIME_NUMBER_RE.finditer(text):
        entity_spans.append((m.start(), m.end(), '[COLOR="Orange"]', '[/COLOR]'))

    for m in PLATFORM_NAME_RE.finditer(text):
        entity_spans.append((m.start(), m.end(), '[COLOR="#FF69B4"]', '[/COLOR]'))

    if guessable_verb and verb_end is not None:
        span = find_noun_phrase_span(text, verb_end)
        if span:
            s, e = span
            overlaps_existing = any(s < b and a < e for a, b, *_ in entity_spans)
            if not inside_any_paren(s, e) and not overlaps_existing:
                verb_color = entity_spans[0][2]
                entity_spans.append((s, e, verb_color, '[/COLOR]'))

    crossing = [sp for sp in entity_spans if any(sp[0] < pe and ps < sp[1] and not (ps <= sp[0] and sp[1] <= pe) for ps, pe in paren_spans)]
    kept = _resolve_overlaps([sp for sp in entity_spans if sp not in crossing])
    inserts = []
    for s, e in paren_spans:
        inserts.append((s, 1, '[COLOR="Gray"][i]'))
        inserts.append((e, -1, '[/i][/COLOR]'))
    for s, e, open_tag, close_tag in kept:
        inserts.append((s, 2, open_tag))
        inserts.append((e, -2, close_tag))
    inserts.sort(key=lambda item: (item[0], item[1]))
    out, pos = [], 0
    for at, _rank, tag in inserts:
        out.append(text[pos:at])
        out.append(tag)
        pos = at
    out.append(text[pos:])
    return ''.join(out)


def format_bbcode(version, date, sections, libraries, terms):
    out = [f'[b][COLOR="Orange"]Version {version}[/COLOR]: [COLOR="Gray"][i]({to_mdy(date)})[/i][/COLOR][/b]', '']
    for name, bullets in sections:
        if name:
            out.append(f'[SIZE="2"][b][COLOR="RoyalBlue"]{name}:[/COLOR][/b][/SIZE]')
        out.append('[LIST]')
        for bullet in bullets:
            colored = colorize_bbcode_bullet(bullet, libraries, terms)
            out.append(f'[*] {colored}')
        out.append('[/LIST]')
        out.append('')
    return '\n'.join(out).rstrip() + '\n'


def kbd_wrap_bullet(bullet, libraries, terms):
    spans = []
    for term, _color in terms:
        m = re.search(r'\b' + re.escape(term) + r'\b', bullet)
        if m:
            spans.append((m.start(), m.end(), '<kbd>', '</kbd>'))
    for lib in sorted(libraries, key=len, reverse=True):
        m = re.search(r'\b' + re.escape(lib) + r'\b', bullet)
        if m:
            spans.append((m.start(), m.end(), '<kbd>', '</kbd>'))
    for m in GENERIC_LIBRARY_RE.finditer(bullet):
        spans.append((m.start(), m.end(), '<kbd>', '</kbd>'))
    for m in SLASH_COMMAND_RE.finditer(bullet):
        spans.append((m.start(), m.end(), '<kbd>', '</kbd>'))
    return _apply_spans(bullet, _resolve_overlaps(spans))


def wrap_text(text, width=90, indent='  '):
    words = text.split(' ')
    lines, current = [], ''
    for word in words:
        candidate = (current + ' ' + word).strip()
        if len(candidate) > width and current:
            lines.append(current)
            current = word
        else:
            current = candidate
    if current:
        lines.append(current)
    if not lines:
        return ''
    result = [lines[0]]
    result.extend(indent + line for line in lines[1:])
    return '\n'.join(result)


def format_github(version, date, sections, libraries, terms):
    out = [f'### Version {version} <sub>*({to_mdy(date)})*</sub>', '']
    for name, bullets in sections:
        if name:
            out.append(f'#### {name}')
        for bullet in bullets:
            wrapped = kbd_wrap_bullet(bullet, libraries, terms)
            out.append(wrap_text('* ' + wrapped))
        out.append('')
    return '\n'.join(out).rstrip() + '\n'


def format_bethesda(version, date, sections):
    out = ['# Changelog', '', f'# VERSION {version} ({date})', '']
    for name, bullets in sections:
        if name:
            out.append(f'## {name}')
            out.append('')
        for bullet in bullets:
            out.append(f'- {bullet}')
        out.append('')
    return '\n'.join(out).rstrip() + '\n'



def esoui_ascii(text):
    out = []
    for ch in text:
        code = ord(ch)
        if code in (0xFEFF, 0x200B, 0x2060, 0x00AD, 0x200E, 0x200F):
            continue
        out.append(ch)
    return "".join(out)

def all_versions(md_text):
    seen = []
    for line in md_text.splitlines():
        header = read_header(line)
        if header and header[1] and header[0] not in seen:
            seen.append(header[0])
    return seen


def write_full(path, entries, marker):
    try:
        with open(path) as f:
            existing = f.read()
    except FileNotFoundError:
        existing = ''
    i = existing.find(marker)
    header = existing[:i] if i > 0 else ''
    with open(path, 'w') as f:
        f.write(header + '\n'.join(esoui_ascii(e).rstrip('\n') + '\n' for e in entries))


def write_bbcode_entry(path, new_entry):
    new_entry = esoui_ascii(new_entry)
    try:
        with open(path) as f:
            existing = f.read()
    except FileNotFoundError:
        existing = ''

    if not existing.strip():
        with open(path, 'w') as f:
            f.write(new_entry)
        return

    lines = existing.splitlines(keepends=True)
    for i, line in enumerate(lines):
        if line.startswith('[b][COLOR="Orange"]Version '):
            header = ''.join(lines[:i])
            rest = ''.join(lines[i:])
            with open(path, 'w') as f:
                f.write(header + new_entry + '\n' + rest)
            return

    with open(path, 'w') as f:
        f.write(existing.rstrip('\n') + '\n\n' + new_entry)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--changelog-md', default='CHANGELOG.md')
    parser.add_argument('--version', required=True)
    parser.add_argument('--library', action='append', default=[])
    parser.add_argument('--term', action='append', default=[])
    parser.add_argument('--terms-file')
    parser.add_argument('--format', choices=['bbcode', 'github', 'bethesda', 'all'], default='all')
    parser.add_argument('--out-bbcode')
    parser.add_argument('--out-github')
    parser.add_argument('--out-bethesda')
    args = parser.parse_args()

    try:
        with open(args.changelog_md) as f:
            md_text = f.read()
    except FileNotFoundError:
        print(f"::error::Could not read {args.changelog_md}", file=sys.stderr)
        sys.exit(1)

    parsed = parse_changelog_md(md_text, args.version)
    if parsed is None:
        print(f"::error::No '### Version {args.version}' or 'Version: {args.version} (...)' entry found in {args.changelog_md}", file=sys.stderr)
        sys.exit(1)
    date, sections = parsed
    terms = load_terms(args.term, args.terms_file)

    if args.format in ('bbcode', 'all'):
        entry = format_bbcode(args.version, date, sections, args.library, terms)
        print('--- BBCode ---')
        print(entry, end='')
        print()
        if args.out_bbcode:
            entries = [format_bbcode(v, *parse_changelog_md(md_text, v), args.library, terms) for v in all_versions(md_text)]
            write_full(args.out_bbcode, entries, '[b][COLOR="Orange"]Version ')
            print(f'Wrote every version to {args.out_bbcode}')
    if args.format in ('github', 'all'):
        entry = format_github(args.version, date, sections, args.library, terms)
        print('--- GitHub (kbd-markdown) ---')
        print(entry, end='')
        print()
        if args.out_github:
            with open(args.out_github, 'w') as f:
                f.write(esoui_ascii(entry))
            print(f'Wrote (overwrote - single latest entry) to {args.out_github}')
    if args.format in ('bethesda', 'all'):
        entry = format_bethesda(args.version, date, sections)
        print('--- Bethesda (plain markdown) ---')
        print(entry, end='')
        print()
        if args.out_bethesda:
            with open(args.out_bethesda, 'w') as f:
                f.write(esoui_ascii(entry))
            print(f'Wrote (overwrote - single latest entry) to {args.out_bethesda}')


if __name__ == '__main__':
    main()
