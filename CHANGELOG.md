# Changes

## 0.2.0 (2026-12-29)

**An early version. Try it with the invented firm or with copies of closed matters, and check every answer yourself.**

### New

- A Windows download that needs no Python and no commands: unpack it, double-click `k-ethical.cmd`, and answer `y`.
- It runs on an office PC without a graphics card. The AI program for Windows is part of the setup.
- Setup downloads with several connections, shows how much is left, and keeps finished parts after an interruption.

### Better

- It needs less memory: 3.8 GB at most on the PC where we measured it, before 5.7 GB.
- ONNX Runtime no longer reports its use to Microsoft over the internet. The README says what Windows itself may still get.
- The quote check no longer overlooks a word that is missing beside "(sic)" or "(emphasis supplied)".

### Fixed

- Git for Windows damaged the sample PDFs.
- Setup could get stuck if it was stopped at the last byte of a download.
- A missing part of Windows was reported as a missing model.

### Changed

- The licence is now the GNU AGPL, version 3. Version 0.1.0 had none.
- Python 3.15 is not supported yet, because ONNX Runtime has no version for it.

### Test results

On the processor alone, without using a graphics card:

| | Short files | Long judgments |
|---|---|---|
| No answer in the files, but it still offered a passage | 3 of 25 | 3 of 20 |
| Answer in the files, and it found the right passage | 10 of 10 | 14 of 20 |
| When it offered a passage, it was the wrong one | 3 of 13 | 5 of 19 |
| Middle waiting time | 10.5 seconds | 26.8 seconds |

On short files, the number of wrong answers is the same as in 0.1.0. Long files were not tested before. The README says how
this was measured.

### Known limits

- In long files it misses about one answer in three, and about one in four passages that it offers is wrong. Read them before
  you confirm.
- An answer takes about half a minute on long files if only the processor is used. Our goal is 10 seconds.
- It was tried on one Windows PC and one Mac, never in a law firm.
- Scanned pages are listed, not read. No High Court judgments. It does not say whether a case is still good law.
- The index holds copies of your text and is not encrypted.
- The Windows download is not signed. PCs with Smart App Control were not tried.

## 0.1.0 (2026-12-27)

The first version, for trying out with invented files.
