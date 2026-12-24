# PDF, Word, images and videos

An agent that opens a PDF or an image pays for all of it, and pays again in the next session. frugly can read such a file once,
and then give the agent only the page, chapter or minute that it needs.

**This is off until you ask for it.** frugly reads only the files that you add. Markdown is different: it is part of the
[graph](search.md#what-the-graph-is) already, so do not add it.

## Add a file

Run this in your project:

```bash
frugly graph --add docs/spec.pdf
```

Or tell your agent: *"Add docs/spec.pdf to frugly."* These are all the commands:

| Command | What it does |
|---|---|
| `frugly graph --add docs/spec.pdf` | Reads one file, or several |
| `frugly graph --add docs` | Reads every PDF, Word file, image and video in that folder |
| `frugly graph --add` | Reads the added files again that changed |
| `frugly graph --add docs/flow.png --text "An order goes from Cart to Ledger"` | Adds a file in your own words, or in those of your agent |
| `frugly graph "how long does shipping to Norway take"` | Finds the sections that fit |
| `frugly graph split_total` | Also shows which documents name this function |
| `frugly graph --drop docs/spec.pdf` | Forgets it. Without a name, it forgets all of them. Your files stay |

```text
$ frugly graph "days to Norway"
documents that fit, with the lines of their text:
  docs/spec.pdf, Page 12: Shipping  .frugly/text/docs/spec.pdf.md:310-342
```

In Claude Code you do not need to ask: when your message fits an added document well, the agent gets this line with it.

## Ideas in a document

`--add` keeps the text. It finds a page by its words, and links a section to the code whose names stand in it. A document often means a function without naming it.
For that, a subagent can read the file and write down its ideas:

```bash
frugly graph --ideas docs/refund-policy.pdf
```

This prints a task. Your agent gives it to a subagent, so the file does not fill your session. Or tell your agent: *"Read the ideas in docs/refund-policy.pdf into frugly."*
The subagent saves a few ideas, each with the code that it is about and the ideas that belong to it, also those of other files:

```text
$ frugly graph "why are refunds rounded"
documents that fit, with the lines of their text:
  docs/refund-policy.pdf, Idea: Refund rounding  .frugly/text/docs/refund-policy.pdf.md:8-12 (read by a model)
what belongs to these ideas:
  Refund rounding: round_cents shop/money.py:1-2; same as Round to cents step
```

- **A model can be wrong.** So these links always say `read by a model`, and never count as certain.
- **It works for scans and pictures too,** without `tesseract`, when the model can see. Videos need `--add` first, because a model reads only their text.
- **frugly calls no model itself.** The subagent runs in your assistant, and costs what a subagent costs there.
- We tried it with a scan and a diagram, and Claude Haiku. It linked both to the right functions, and to each other. We did not measure more.

## What it needs

| File | Sections | It needs |
|---|---|---|
| Word, `.docx` | One for each heading | Nothing |
| PDF | One for each page | `pdftotext`, from the package `poppler-utils`; with Homebrew, `poppler` |
| A scanned PDF | One for each page, up to 200 | `pdftoppm`, from the same package, and `tesseract` |
| Image: PNG, JPEG, GIF, WebP, BMP, TIFF | The text in it | `tesseract` |
| SVG | The text in it | Nothing |
| Video with subtitles: `talk.srt` or `talk.vtt` next to `talk.mp4` | One for each two minutes | Nothing |
| Video with subtitles inside | The same | `ffmpeg` |
| Any other video | The same | `ffmpeg` and `whisper`, which can take as long as the video |

- **frugly installs none of these programs.** It uses them when they are there, and says what is missing.
- **Without the program, your agent can do it.** It looks at the image once and saves what it shows with `--text`. For a diagram this
  is better than reading the text in it, because it also says how the parts belong together.
- **An old `.doc` file** has to be saved as `.docx` first. Images inside a Word file or a PDF are not read.

## Good to know

- The text is in `.frugly/text` in your project, on your machine only. Git ignores it. Each developer adds the files for themselves.
- A changed PDF or Word file is read again with the next `frugly graph`. For images and videos, frugly says that they changed.
- The file has to be inside the project.
- `whisper` downloads its model the first time it runs. frugly itself makes no network calls for this.
- [Graphify](https://github.com/Graphify-Labs/graphify) links the ideas of all your documents, images and videos in one go. frugly does it only for the files that you name.

## Does it help?

**Yes, in a small test.** We asked Claude Haiku three questions about a PDF of 25 pages, twice each. With the file added, an answer
cost 52% less and took 49% fewer tokens, and all six answers were right. [The numbers](measurements.md#a-pdf-by-page).

We tested Word files, subtitles and `pdftotext` with real files, and an image that the agent described. `tesseract`, `ffmpeg` and `whisper`
were tested with stand-ins only, so tell us when something goes wrong there.
