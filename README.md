# k-ethical

Private search and citation checking for Indian law firms. It runs on one computer in the office, and after setup it
needs no internet.

- **My files.** Ask a question about your case files. You get the exact passages, with the file and page.
- **Check a draft.** Each Supreme Court citation and quote in a draft is compared with the public law reports.
- **Case law.** Search Supreme Court judgments from 2024 onwards. This is plain search, without the AI.

This is an early version (0.1). It was tested on an invented firm, never on real client files.

## Install

You need Python 3.11 or newer, [llama.cpp](https://github.com/ggml-org/llama.cpp), about 5 GB of free disk space and
8 GB of memory.

| | Windows | Mac |
|---|---|---|
| 1. Local AI program | `winget install llama.cpp` | `brew install llama.cpp` |
| 2. Get the code | `git clone https://github.com/anshulkaithakkal/k-ethical.git` | the same |
| 3. Go into the folder | `cd k-ethical` | the same |
| 4. Python environment | `py -3.11 -m venv .venv` | `python3.11 -m venv .venv` |
| 5. Switch it on | `.venv\Scripts\activate` | `source .venv/bin/activate` |
| 6. Install | `pip install -e .` | the same |
| 7. Download data and models | `k-ethical setup` | the same |

Do this in a folder that iCloud, OneDrive or another service does not sync. **Windows has not been tested yet.**

## Use

```
k-ethical
```

It asks which folder it may read, shows how many files are there, and reads nothing until you agree. Each subfolder is
one matter. To try it with the invented firm, use the `sample/firm` folder. Then type a question:

```
> When does the lease end?
Which matter?
  1. Asha Verdan v Northfield School (termination)
  2. Harbans Textiles v Lakeview Estates (eviction)
  3. Meher Traders v Bluepeak Agro (cheque bounce)
Number: 2
Looking in: Harbans Textiles v Lakeview Estates (eviction)

[1] lease deed.pdf, page 1
    ...
```

- It looks in one matter at a time, and always shows which.
- If the AI finds no passage that answers the question, it gives no answer. `/close` shows the closest passages, marked as
  not an answer. The AI can still pick a wrong passage, so read it before you rely on it.
- `/check draft.docx` checks a draft, `/cases` searches Supreme Court judgments, `/open 1` opens a file, and `/unread`
  lists what could not be read. `/help` shows everything.

Without the chat: `k-ethical index FOLDER` and `k-ethical check draft.docx`. The web page is still there as
`k-ethical serve`, and will be removed.

## What the citation results mean

| Result | Meaning |
|---|---|
| **Quote found** | The case is in our data and the quoted words are in the judgment |
| **Case found, quote not checked** | The case is in our data, or more than one case fits. There was no quote, or it could not be confirmed |
| **Mismatch** | The number belongs to other parties, or the quoted words are not in the judgment itself |
| **Not in our index** | We have no such case. **This does not mean that it is false:** our data has gaps |
| **Could not check** | A High Court case, or something that we cannot read |

- A quote whose "..." leaves out a word such as "not", or that changes words in [brackets], is never shown as found. The
  words that were left out are shown.
- A quote that stands only in the headnote is a mismatch, because editors wrote the headnote and not the court.
- Case names and numbers are checked against 38,439 reported Supreme Court cases since 1950. Quotes can be checked for the
  1,966 of them that we hold in full, 2024 onwards.
- SCC, AIR and other private report numbers cannot be looked up. Those cases are matched by party names and year.

## What leaves the office

Nothing, once setup is done. The AI model, the index and your files stay on this computer, and the app answers only to
this computer. `k-ethical setup` downloads public judgments and models, and sends nothing about you.

Three things are up to you:

- **Synced folders.** Files in iCloud, OneDrive, Google Drive or Dropbox have already left the office. The app warns you
  about the common ones.
- **The index holds copies of your text.** It is in the `.k-ethical` folder in your home folder. It is not encrypted, so
  switch on BitLocker or FileVault.
- **Everyone who uses this computer account can open every matter.** There are no logins yet.

## How far to trust it

| Measured | Result |
|---|---|
| Sentences from real judgments, recognised as true quotes | 882 of 882 |
| The same sentences with one word removed or "not" added, wrongly accepted | 0 of 882 |
| Planted citations in a test draft, given the right result | 20 of 20 |
| Questions where the AI's first passage was right, looking in one matter | 20 of 20 |
| The same questions, looking in all matters | 18 of 20 |
| Questions with no answer in the files, where it said so, in one matter | 5 of 5 |
| The same questions, looking in all matters | 3 of 5 |
| Middle waiting time for an answer, on an Apple M1 with 8 GB | 5.1 seconds |

The invented firm has 12 short files, and the same person wrote the files and the questions. Expect lower scores on real files.
**Choose one matter when you can**, and always look at "Other close passages" too. Details are in [results](results), and `scripts/` has the programs that measure them.

**The AI only picks passages. It writes nothing.** We tried short AI summaries and took them out: one said the opposite of
the passage that it summarised.

## Limits

- It does not say whether a case is still good law, or whether it supports your argument.
- Scanned pages are not read. Each one is listed, so that you know what a search cannot find.
- Search by meaning works in English. Hindi and Punjabi are found only by the exact word, and not at all in files that use
  old fonts such as Asees or Kruti Dev. The app lists those files when it recognises the font.
- No High Court judgments.
- A quote that runs across a footnote or a page break can come out as a mismatch. The closest passage is shown next to it.
- Only citations in common formats are recognised, so a citation that is not in the list was not checked. The same goes for
  quotes of one or two words. Other quotes that cannot be matched to a case are listed as not checked.
- Names are compared by spelling. A real case can come out as a mismatch if the public data spells a party differently.

## Development

```
pip install -e ".[dev]"
ruff check . && pytest
python scripts/evaluate.py
python scripts/evaluate_citations.py
python scripts/evaluate_draft.py
```

Judgments: [Indian Supreme Court Judgments](https://registry.opendata.aws/indian-supreme-court-judgments/), CC-BY-4.0. Language model:
Qwen3 4B, Apache-2.0. Search model: bge-small-en-v1.5, MIT.
