# Books: what we take from KOReader (22 Dec 2026)

For step 7 of FOUNDATION.md. Tags: ✓ checked at the source or measured, ~ secondary, ? unverified, ≈ estimate. KOReader read at its source: v2026.07.1, [code](https://github.com/koreader/koreader), [guide](https://koreader.rocks/user_guide/), wiki, [release notes](https://github.com/koreader/koreader/releases). Ideas only: its licence is AGPL-3.0 ✓ (file COPYING).

**What he reads decides the order.** His folder of one semester (2-1) has 1,090 PDFs ✓: 462 have wide pages (slides), 48 % of all pages. In a sample of 218 files 79 % carry letters, 21 % are pictures only ✓. Books on the Kindle: 2 PDFs, 3 saved pages. So: slides first, novels last.
**We have already ✓:** margins cut off, columns with 60 dots of overlap, dictionary, highlights with notes, bookmarks, font, spacing, margins, darker letters, sending from the Mac.

## 1. What we take, in order
Hours ≈ one agent's work with tests, once today's Books runs under Ink. All but 2's "by kind" exist in KOReader ✓.

| | He gets | How it works in ours | h | Risk |
|--:|:--|:--|--:|:--|
| 1 | **Slides that fill the glass**, letters a third larger | Rotate in the Control Panel; a tap right = next slide. The file remembers it | 1 | needs Ink (part 5) |
| 2 | **Settings per file** | Nothing to press: size, page kind, turned or not, darkness stay with the file; a new file takes the last ones of its kind (slides, pages, text) | 0.5 | low |
| 3 | **The same cut on every page.** Without margins letters are 18 to 63 % larger (three of his PDFs ✓) | Automatic. Today each page is cut by itself, so the size jumps; new: one cut from about 12 pages, odd and even apart | 0.5 | page with a wide figure: falls back to its own cut |
| 4 | **Zoom to a column, and on from there** | Pinch on a column: it fills the width. Taps go down it, then the next column, then the next page. Pinch together = whole page. "Columns" in Aa: the whole file | 1.5 | finding columns on odd pages; not tried yet on a real two-column paper |
| 5 | **Flow: small print set anew in large letters** | Aa > Page > Flow, then Size. The *pictures* of the words are set in new lines; formulas, tables, figures stay whole | 4 | the hardest; formulas inside a line |
| 6 | **Find** | A word in the menu; hits come as rows with page and line, tap = go there | 1 | none in scans |
| 7 | **Notes and links without getting lost** | Tap a footnote's sign: it opens in a small sheet beside it. Tap another link: go there; Back (left edge) returns | 1.5 | links in PDFs are tiny: 40 dots of tolerance, else the tap turns the page |
| 8 | **Go to: chapters** | Tap the page number in the menu: chapters of the file, the present one marked; the slider stays above | 0.5 | he removed "Contents" on 21 Dec: ask |
| 9 | **Highlights he can remove and use** | Tap a highlight: Note, Send, Remove. Bookmarks and highlights become one list, "Marks"; its one tool sends all to the computer as Markdown with page numbers | 1 | works in Scroll too (today it does not) |
| 10 | **Clean scans** | Aa > Darker (exists) also turns the grey ground white; pictures in a page are left alone | 0.5 | pencil notes may vanish: three steps, first is off |
| 11 | **Time left** | One line in the menu, never on the page: "page 12 of 40, about 9 min to the end of the chapter". Counts 5 to 120 s a page, as KOReader does ✓ | 0.5 | wrong for the first 10 pages: says nothing until then |
| 12 | **Hyphens** in web articles and novels | Nothing to press. MuPDF 1.27 can do it ✓, but only when the file names its language; our own saved pages do not, so today they get none ✓. One word in `companion/epub.py` (frozen now, so with step 7) | 0.2 | whole-book page count takes twice as long (part 4) |

Sum ≈ 13 h. **1 to 4 (3.5 h) give most of it;** 5 only after he has used Columns for a week.

## 2. What we leave out
- Cover on the sleeping screen: his house sleeps there, settled.
- A line of progress on the page: crowded; it is in the menu.
- Reading statistics, calendars, book map: item 11 is enough.
- Night mode for pictures: Ink's dark mode does it for all apps; Books only says "this part is a picture".
- Reading letters out of scans (OCR): the computer can do it before sending (OCRmyPDF, ~).
- Straightening scans, comics panel by panel: no such files on his Kindle.
- Vocabulary trainer, Wikipedia, translation: Ask Sonnet. Catalogues, Calibre, sync, RSS: he sends from the Mac and saves from Web.
- Style tweaks, profiles, gesture editor, plugins: what makes KOReader crowded.
- Highlights written into the PDF: changes his file. Export instead.

## 3. How it looks: still four places
1. **The page:** only the page. Tap left / right turns, tap in the middle opens the menu, left edge = Back.
2. **The menu, at the top as today:** Back, title, dictionary, Aa, ribbon / the slider with page and time left (tap = chapters) / **Marks, Find,** Scroll. As many buttons as now.
3. **Aa, five rows at most.** Text: Size, Spacing, Margins, Font, Darker. PDF: Page (Whole, Columns, Flow), Darker, and Size only in Flow.
4. **Beside the finger:** on words Copy, Send to Mac, Ask Sonnet, Dictionary, Highlight. On a highlight Note, Send, Remove. On a footnote its text.

A row that does nothing for this file is not shown, instead of grey.

## 4. The engine: MuPDF stays
Measured on his Kindle, 22 Dec, his files (the novel is made up), at times beside other jobs ✓:

| | MuPDF 1.27.2 (in use) | KOReader's engines |
|:--|--:|--:|
| Slide, screen width | 176 to 268 ms, again 140 to 240 | |
| A4 page of text, screen width | 92 to 322 ms, again 25 to 125 | |
| Scan (36 MB file) | 240 ms, again 160 | |
| Letters and places of a page | 12 to 144 ms (one file 536) | |
| Flow of one page | not built; ≈ 0.4 to 0.8 s | k2pdfopt: 0.6 to 1.4 s; a slide 3.0 s |
| Saved web page: open and count | 0.2 to 0.25 s | crengine: 0.2 to 0.3 s |
| Novel, 100,000 words | 1.6 s, with hyphens 3.4 s | crengine: 0.8 s (whether with hyphens: ?) |
| One page of it | 20 ms | 13 to 27 ms |
| Find in 48 slides / 204 pages | 0.5 s / 4.4 s | |
| Most memory | 13 to 58 MB, its own process | 10 to 31 MB |

- crengine is faster for novels, but a second engine for what he reads least. Instead: show the page at once, count the rest behind it, and draw the next page ahead.
- **One of his textbooks (Huth & Ryan) has letters without meaning inside ✓:** no dictionary, no Find, no copying there. So Flow must move pictures of words, never retype the text. Books should say "this file has no readable letters".
- MuPDF's own page search gives 0 hits from a script ✓: we search the page's text ourselves (those are the times above).

**Licences ✓:** MuPDF [AGPL-3.0](https://github.com/ArtifexSoftware/mupdf/blob/1.27.2/COPYING) or [paid](https://artifex.com/licensing); k2pdfopt AGPL-3.0; crengine GPL. English hyphens (tex-hyphen, inside MuPDF): free to copy with their notice. WordNet 1.7, on the Kindle: free, also for changes, with its notice. MuPDF's fonts Charis, Noto, Nimbus: OFL; Literata, if he wants a book letter: OFL.
**If this becomes open source:** today MuPDF is a program of its own that we talk to through a pipe; the [GNU FAQ](https://www.gnu.org/licenses/gpl-faq.html#MereAggregation) calls that "normally" separate. Then our code can have any licence, `render.js` goes under AGPL, and MuPDF's source must be offered with any image we give out. Linked *into* Books, all of Books is AGPL. So keep the pipe. (My reading, no lawyer's.)

## 5. What Ink and the kit lack today
1. **Turned pages:** no message says "you are 1448 x 1072 now". Needed in SHOW, with fingers and sheets turned too. Item 1 waits for it.
2. **Words marked in an app:** no message for Copy, Send, Ask with text, place and what stands around it. The line and `text_clip` have the format; the wire between app and Ink does not.
3. **Pinch:** Ink enlarges the picture it has while the fingers move, the app sends the sharp one at the end. Today the app gets only numbers.
4. **A new file has arrived:** a word from Ink, so the shelf need not look for itself.
5. **Kit:** a small sheet beside the finger with text of any length (footnote, dictionary), a row of hits with the word marked. Slider, menu, rows, switch, question exist.
6. **Asleep or reading?** The app must hear when the Kindle sleeps, else item 11 counts the night.
