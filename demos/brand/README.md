# Title card style

The title cards of all demo videos share the files in this directory, so type, layout and motion stay the same from video to video.

- `cards.css` defines the text styles and the animations.
- `render-card.mjs` turns an SVG card into a video. It embeds the font, reads the colors from the brand file in the video's workspace and puts each `reveal` line and each `item` behind its own clip area.
- `background.svg` is the color gradient behind the title cards and the windows. It replaces the `background` rectangle of a card.
- `wordmark.svg` is the logo for dark backgrounds. Its "paperless" is a lighter green (`#5cc486`) than the logo's `#237B45`, which is hard to read on the dark background.
- `inter-display-*.woff2` are Latin subsets of Inter Display, the typeface of the logo, under the license in `OFL.txt`.

A card is a 1920×1080 SVG that uses these classes and sets only positions and text:

| Class | Use |
|---|---|
| `background` | a rectangle that is replaced by the gradient |
| `panel`, `accent` | fill colors from the brand file |
| `kicker`, `title`, `heading` | text sizes; text without a class is 54 px |
| `reveal` | a text line that slides up; lines follow each other in document order |
| `bar` | the accent bar beside a title |
| `disc`, `ring` | the circles behind the logo, which grow from nothing and then pulse |
| `logo` | fades in; use `href="brand/wordmark.svg"` |
| `item` | a list entry that slides up when a narration cue starts; `data-cue="1"` is the second cue, and `data-delay` adds seconds to its start |
| `show`, `dim` | fades in, or fades to 30 %, at `data-cue` plus an optional `data-delay` in seconds |
| `fly`, `fly gone` | travels from the offset `--from` by way of `--via` to its place at `data-cue`; `gone` disappears there |
| `chip` | a short label on a colored field |

`annotate.mjs` draws the marks in screen recordings: click circles, boxes, arrows, the oval picture and messages that slide up.

Change timing in `cards.css`, not in a card. For another product, use its colors in the brand file and replace `wordmark.svg`.
