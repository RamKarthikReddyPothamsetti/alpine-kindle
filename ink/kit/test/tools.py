"""Where the tools for marked words lie, for the tests of all apps that have them: they stand in one row beside the words (kit_menu, line)."""
PART = {'Copy': 141, 'Ask': 118, 'Share': 164, 'Dictionary': 260, 'Highlight': 217, 'Note': 141, 'Dehighlight': 262, 'Open': 143, 'Copy address': 282, 'Paste': 150}
def part(names, name): return 10 + sum(PART[n] for n in names[:names.index(name)]) + PART[name] // 2
def tool(names, name, foot, middle, w=1072):
    """The place of one of them: names is all the row has, foot where the marked words end, middle that of what is marked."""
    names = names.split(); wide = min(20 + sum(PART[n] for n in names), w - 112)
    return max(56, min(middle - wide // 2, w - 56 - wide)) + part(names, name), foot + 91
