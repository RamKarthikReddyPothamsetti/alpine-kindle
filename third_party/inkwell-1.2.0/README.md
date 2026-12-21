# Inkwell 1.2.0: the terminal's source files

Unmodified upstream copies from github.com/pragyaangaur/inkwell, tag v1.2.0,
commit d1fc9d9ef911777fb5db14541fd5b841fd7c1f03. Fetched on 19 Dec 2026 with
the GitHub contents API (`gh api repos/pragyaangaur/inkwell/contents/<path>?ref=v1.2.0`,
raw). The folder layout is the repository's. Do not edit these files:
term-small/ patches copies of them in its own build folder.

Licence: MIT (LICENSE). The fonts are under the SIL Open Font Licence (fonts/OFL-*.txt).

| File | Why it is here |
|---|---|
| src/ui/term.c | the terminal app |
| src/ui/ui.h, eink.h, gfx.h, icons.h, sleep.h | headers term.c includes |
| third_party/stb/stb_truetype.h | font rasteriser, included by eink.h |
| LICENSE | Inkwell's MIT licence |
| fonts/Inter-Regular.ttf, Inter-SemiBold.ttf, JetBrainsMono-Regular.ttf, Cormorant-Bold.ttf | the four faces the terminal draws with; used only by the Mac preview in term-small/preview (on the Kindle they are in /usr/share/fonts/inkwell/) |
| fonts/OFL-inter.txt, OFL-jetbrainsmono.txt, OFL-cormorantgaramond.txt | the fonts' licences |
