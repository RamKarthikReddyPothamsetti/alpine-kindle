"""Claude writes Markdown; the small screen shows plain text with three light marks: a heading is a line that begins with "# ", a list has "- " or "1. ", code stands four blanks in.
Light() takes the answer as it comes, in pieces of any size, and gives text that is never taken back: a line goes out up to the first letter that could still turn into a mark, the rest
when the line is whole. What only looks like a mark (2 * 3, snake_case, a lone bracket) stays as it was written."""
import html, re

MARKS = r"\`*_~[]<>&!|"                          # from one of these on, a line that is not whole yet may still change
TAG = re.compile(r"<!--.*?-->|</?[A-Za-z][^<>]*>")
LINK = re.compile(r"<((?:https?://|mailto:)[^<>\s]+)>")
ENTITY = re.compile(r"&(?:#\d{1,7}|#[xX][0-9a-fA-F]{1,6}|[A-Za-z][A-Za-z0-9]{1,31});")
UNSEEN = re.compile("[\0-\x08\x0b-\x1f\x7f]")    # letters nobody sees; one of them would end the answer (PROTOCOL.md of the line)


def closing(s, i, a, b):
    """The place of the `b` that belongs to the `a` at i, or -1."""
    depth = 0
    while i < len(s):
        if s[i] == "\\": i += 1
        elif s[i] == a: depth += 1
        elif s[i] == b:
            depth -= 1
            if not depth: return i
        i += 1
    return -1


def paired(bits):
    """bits: texts, and runs of * _ ~ as [letter, how many, may open, may close]. Runs that belong together go, all others are letters."""
    for at, run in enumerate(bits):
        if isinstance(run, str) or not run[3]: continue
        for other in reversed([b for b in bits[:at] if not isinstance(b, str)]):
            if other[0] != run[0] or not other[2] or not run[1]: continue
            n = min(other[1], run[1])
            if run[0] == "~" and n < 2: continue
            other[1] -= n; run[1] -= n
    return "".join(b if isinstance(b, str) else b[0] * b[1] for b in bits)


def words(s):
    """One line without its marks."""
    bits, i = [], 0
    while i < len(s):
        c, whole, end = s[i], None, i + 1
        if c == "\\" and end < len(s) and not s[end].isalnum() and not s[end].isspace(): whole, end = s[end], end + 1
        elif c == "`":
            while end < len(s) and s[end] == "`": end += 1
            run = s[i:end]; stop = re.search("(?<!`)" + run + "(?!`)", s[end:])
            if stop: whole, end = s[end:end + stop.start()].strip() or run, end + stop.end()
            else: whole = run
        elif c == "[" or s.startswith("![", i):
            begin = i + (c == "!"); stop = closing(s, begin, "[", "]"); after = s[stop + 1:stop + 2] if stop > 0 else ""
            far = closing(s, stop + 1, after, ")" if after == "(" else "]") if after and after in "([" else -1
            if far > 0: whole, end = words(s[begin + 1:stop]), far + 1
        elif c == "<":
            link = LINK.match(s, i); tag = TAG.match(s, i)
            if link: whole, end = link.group(1), link.end()
            elif tag: whole, end = " " if tag.group().lower().startswith("<br") else "", tag.end()
        elif c == "&":
            sign = ENTITY.match(s, i)
            if sign: whole, end = html.unescape(sign.group()), sign.end()
        elif c in "*_~":
            while end < len(s) and s[end] == c: end += 1
            left, right = s[i - 1:i], s[end:end + 1]
            inside = left.isalnum() and right.isalnum() and (c == "_" or end - i == 1)          # 2*3, a_name: part of a word
            whole = [c, end - i, bool(right.strip()) and not inside, bool(left.strip()) and not inside]
        bits.append(c if whole is None else whole); i = end
    return paired(bits)


class Light:
    def __init__(self): self.line, self.out, self.fence, self.begun = "", 0, "", False      # out: letters of this line that have gone; fence: we are in code, which this ends

    def feed(self, piece):
        *whole, self.line = (self.line + UNSEEN.sub("", piece)).split("\n")
        return "".join(map(self.ends, whole)) + self.early()

    def finish(self):
        line, self.line = self.line, ""
        return self.ends(line) if line else ""

    def early(self):
        """What is certain of a line that is still being written."""
        if self.fence or not re.match(r"[^\W\d_]", self.line): return ""                     # what a line is, its first letter says; a number may begin a list
        sure = self.line[:next((i for i, c in enumerate(self.line) if c in MARKS), len(self.line))].rstrip()
        return self.gives(sure)

    def gives(self, text):
        new = text[self.out:] if self.out else ("\n" if self.begun else "") + text
        self.out, self.begun = max(self.out, len(text)), True
        return new

    def ends(self, line):
        text = self.block(line.rstrip())
        new = "" if text is None else self.gives(text)
        self.out = 0; return new

    def block(self, s):
        """A whole line as it is shown; None: it was only a mark."""
        fence = re.match(r"\s*(`{3,}|~{3,})", s)
        if self.fence:
            if fence and fence.group(1).startswith(self.fence) and s.strip() == fence.group(1): self.fence = ""; return None
            return "    " + s if s else ""
        if fence and "`" not in s[fence.end():]: self.fence = fence.group(1); return None
        s = re.sub(r"^\s{0,3}(?:>\s?)+", "", s)
        if re.fullmatch(r"\s*(?:(?:\*\s*){3,}|(?:-\s*){3,}|(?:_\s*){3,}|=+)", s) or re.match(r"\s{0,3}\[[^\]^]+\]:\s*\S", s): return None      # a rule, or where a link leads
        if "|" in s:
            cells = [c.strip() for c in re.split(r"(?<!\\)\|", re.sub(r"^\s*\||(?<!\\)\|$", "", s))]
            if all(re.fullmatch(":?-+:?", c) for c in cells): return None
            return "  ".join(map(words, cells))
        head = re.match(r"\s{0,3}#{1,6}(?:\s+|$)(.*?)(?:\s+#+)?$", s)
        if head: return "# " + words(head.group(1)) if head.group(1) else ""
        item = re.match(r"(\s*)(?:[-*+]|(\d{1,9})[.)])\s+(.*)$", s)
        if item: return "  " * min(len(item.group(1).expandtabs(4)) // 2, 3) + (item.group(2) + ". " if item.group(2) else "- ") + words(item.group(3))
        return words(s.strip())
