# k-ethical

Private search and citation checking for Indian law firms. It runs on one computer in the office, and after setup it
needs no internet.

- **My files.** Ask a question about your case files. You get the exact passages, with the file and page.
- **Check a draft.** Each Supreme Court citation and quote in a draft is compared with the public law reports.
- **Case law.** Search Supreme Court judgments from 2024 onwards. This is plain search, without the AI.

This is an early version (0.1). It was tested on an invented firm, never on real client files.

## Install

You need Python 3.11 to 3.14, about 5 GB of free disk space and 8 GB of memory. Python 3.15 does not work yet, and on an
Intel Mac or macOS 13 use 3.11. A graphics card is not needed. The AI runs in
[llama.cpp](https://github.com/ggml-org/llama.cpp), which setup installs on Windows if it is not there yet. In step 4, use the
number of your Python version.

| | Windows | Mac |
|---|---|---|
| 1. Local AI program | comes with step 7 | `brew install llama.cpp` |
| 2. Get the code | `git clone https://github.com/anshulkaithakkal/k-ethical.git` | the same |
| 3. Go into the folder | `cd k-ethical` | the same |
| 4. Python environment | `py -3.14 -m venv .venv` | `python3.11 -m venv .venv` |
| 5. Switch it on | `.venv\Scripts\activate` | `source .venv/bin/activate` |
| 6. Install | `pip install -e .` | the same |
| 7. Download data and models | `k-ethical setup` | the same |

Do this in a folder that iCloud, OneDrive or another service does not sync. On Windows this was tried on one computer, with
Windows 11. If Microsoft's C++ runtime is missing there, setup says how to install it.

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

I am not certain. These words in your files may answer it:
  [1] "ends on 31 March 2026"

[1] lease deed.pdf, page 1
    ...

Does this answer your question? (y/n)
```

- It looks in one matter at a time, and always shows which.
- **It does not guess.** Without words in your files that answer the question, it gives no answer. `/close` shows the closest
  passages, marked as not an answer.
- **You confirm what it finds.** It shows the exact words that it relies on. The AI is sometimes wrong here, so read them.
- It understands follow-ups such as "and the rent?", and asks "Do you mean ...?" before it searches. If a question is not
  clear, it asks back.
- `/check draft.docx` checks a draft, `/cases` searches Supreme Court judgments, `/open 1` opens a file, and `/unread`
  lists what could not be read. `/help` shows everything.

Without the chat: `k-ethical index FOLDER` and `k-ethical check draft.docx`.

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

Nothing, once setup is done. The AI model, the index and your files stay on this computer. The AI runs as a separate
program that only this computer can reach, with a password that changes every time. `k-ethical setup` downloads public
judgments and models, and sends nothing about you.

ONNX Runtime, which runs the search model, normally reports its use to Microsoft. k-ethical switches that off. On Windows,
ONNX Runtime can still give Windows itself some messages about its use. Whether Windows passes them on depends on your
Windows privacy settings.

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
| **New questions with no answer in the files, where it still offered a passage** | **3 of 25** |
| New questions with an answer, where it found the right passage | 10 of 10 |
| New follow-up questions, where it found the right passage | 9 of 10 |
| The questions used to build the checks: wrongly offered / found | 0 of 20 / 20 of 20 |
| Middle waiting time for an answer, on an Apple M1 with 8 GB | 6.5 seconds |

**It can still offer words that do not answer the question.** For example, it offered the date on a notice for the question
when the client received it. That is why it asks you to confirm.

The invented firm has 12 short files, and the same person wrote the files and the questions. Expect lower scores on real files.
Details are in [results](results), and `scripts/` has the programs that measure them.

**The AI only picks passages and rewrites follow-up questions. It never writes an answer.** We tried short AI summaries and took them out: one said the opposite of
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
python scripts/evaluate.py            # about ten minutes
python scripts/evaluate_citations.py
python scripts/evaluate_draft.py
python scripts/make_windows_zip.py dist   # the Windows download, about a minute
```

Judgments: [Indian Supreme Court Judgments](https://registry.opendata.aws/indian-supreme-court-judgments/), CC-BY-4.0. Language model:
Qwen3 4B, Apache-2.0. Search model: bge-small-en-v1.5, MIT.
