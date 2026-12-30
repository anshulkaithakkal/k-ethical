# k-ethical

Private search and citation checking for law firms. It runs on one computer in the office, and after setup it
needs no internet.

- **My files.** Ask a question about your case files. You get the exact passages, with the file and page.
- **Check a draft.** Each Indian Supreme Court citation and quote in a draft is compared with the public law reports.
  Quotes can only be checked for judgments from 2024 onwards.
- **Case law.** Search Indian Supreme Court judgments from 2024 onwards. This is plain search, without the AI.

**This is an early version (0.2).** It was tested on an invented firm and on public judgments, never on real client files. In
long files it missed 17 of 80 answers. In 14 of the 77 cases where it offered something, it was wrong. An answer took about
half a minute on the processor alone. Try it with copies of closed matters, and check every answer.

## Install

### Windows

You need Windows 11 and about 5 GB of free disk space. You do not need Python or an administrator, and the app does not need a
graphics card. It was tested only on a Windows PC with 16 GB of memory, where it used up to 4.2 GB. 8 GB may be enough if other
programs are closed. Use a folder that OneDrive or another service does not sync.

1. Download `k-ethical-0.2.0-windows.zip` from [release 0.2.0](https://github.com/anshulkaithakkal/k-ethical/releases/tag/v0.2.0).
2. Right-click the file, choose **Properties**, tick **Unblock**, and press OK. Without this, Windows may warn about a file
   from the internet, because the app is not signed yet. Then right-click it again and choose **Extract All**.
3. In the new folder, open the folder inside it and double-click `k-ethical`. Windows may show it as `k-ethical.cmd`. Answer
   `y` when it offers to download what is missing. That is 3.2 GB, and it took 15 minutes on one fast connection.

### Mac, or from the source code

You need Python 3.11 to 3.14, about 5 GB of free disk space, and 8 GB of memory on a Mac. For Windows, see above. Python 3.15
does not work yet, and on an Intel Mac or macOS 13 use 3.11. A graphics card is not needed. The AI runs in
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
one matter. To try it with the invented firm, press Enter in the Windows download, or use the `sample/firm` folder of the source code. Then
type a question:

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

- Start with a folder that holds a copy of one matter as its only subfolder. Reading shows no progress yet: 347 pages of plain
  text took 44 seconds, and PDF files can take longer.
- It looks in one matter at a time, and always shows which.
- **It can say no.** Without words in your files that answer the question, it should give no answer. `/close` shows the closest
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
- Case names and numbers are checked against 38,732 reported Supreme Court cases since 1950. Quotes can be checked for the
  2,259 of them that we hold in full, 2024 onwards. These numbers are from 29 December 2026. Setup fetches the newest data.
- SCC, AIR and other private report numbers cannot be looked up. Those cases are matched by party names and year.

## What leaves the office

Once setup is done, the app sends nothing about your files or questions. One exception on Windows, which has nothing to do with
their content, is explained below. The AI model, the index and your files stay on this computer. The AI runs as a separate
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

Measured on 29 and 30 December 2026, unless it says otherwise:

| Questions, answered by the processor alone | Short files | Long judgments | 15 new judgments |
|---|---|---|---|
| **No answer in the files, but it still offered a passage** | **3 of 25** | **3 of 20** | **7 of 60** |
| Answer in the files, and it found the right passage | 10 of 10 | 14 of 20 | 49 of 60 |
| Answer in the files, but it offered only other passages | 0 of 10 | 2 of 20 | 2 of 60 |
| **When it offered a passage, it was the wrong one** | **3 of 13** | **5 of 19** | **9 of 58** |
| Middle waiting time (our goal is 10 seconds) | 9.8 seconds | 25.5 seconds | 25.7 seconds |
| Longest waiting time | 21 seconds | 44 seconds | 46 seconds |

| Citations and quotes | Result |
|---|---|
| Sentences from real judgments, recognised as true quotes | 6,664 of 6,665 |
| The same sentences with one word removed or "not" added, wrongly accepted | 0 of 6,665 |
| Planted citations in a test draft, given the right result | 20 of 20 |

**It can still offer words that do not answer the question.** For example, it offered the date on a notice for the question
when the client received it. That is why it asks you to confirm.

**In long files it misses about one answer in five.** So "no answer" does not mean that there is none. `/close` shows the
closest passages.

- Short files are the invented firm: 12 files, written together with the questions. Expect lower scores on real files.
- Long judgments are 15 public Supreme Court judgments in three matters, as plain text and not as PDF. The 40 questions were
  written before the AI was tested on them, and nothing was changed afterwards to do better.
- The new judgments are 15 others, in 3 matters. Their 120 questions were fixed before the app was asked, and each was
  asked once. Almost all of them ask for one date, sum or other number that stands in one file. Questions that need several
  documents were not tested.
- From now on, these 120 questions are a regular check. The next choice between two versions needs new ones.
- None of the questions come from a lawyer.
- These are still few questions. With 7 wrong of 60, the true rate can be anywhere from 5 to 23 in 100.
- The PC has a six-core AMD Ryzen 5 5600G and 16 GB of memory. It also has a graphics card, which the app did not use.
- On an Apple M1 with 8 GB, where llama.cpp normally uses the built-in graphics, the middle waiting time on short files was
  6.5 seconds (27 December 2026). Long judgments were not tried there.
- The questions used to build the checks are not in the table: 0 of 20 wrongly offered, and 20 of 20 found.
- Of 10 new follow-up questions, it found the right passage for 9.
- The quote test shows that the exact comparison works. It does not show how the check does on real drafts, with typing errors
  or changed numbers.
- The one true quote that was not recognised has [brackets] in the judgment itself. The app asks you to check it.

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

## Licence

[GNU AGPL, version 3](LICENSE), with [one extra permission](LICENSE-EXCEPTION.md) for the Microsoft files in the Windows
download. You may use, change and pass on the app. If you pass on a changed version, or let others use one over a network, you
must give them its source code under the same licence. The programs inside the download have their own licences, listed in its
`packages.txt`. For the Microsoft files, you agree to [these terms](MICROSOFT-FILES.md) by using the download.

## Development

```
pip install -e ".[dev]"
ruff check . && pytest
python scripts/evaluate.py my-pc      # about half an hour without a graphics card
python scripts/evaluate_citations.py
python scripts/evaluate_draft.py
python scripts/make_windows_zip.py dist   # the Windows download, about a minute
```

Judgments: [Indian Supreme Court Judgments](https://registry.opendata.aws/indian-supreme-court-judgments/), CC-BY-4.0. Language model:
Qwen3 4B, Apache-2.0. Search model: bge-small-en-v1.5, MIT.
