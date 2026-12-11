# College data verification log

Date: 11 Dec 2026. The source PDFs were downloaded from bmsit.ac.in and rendered as page images. They are scans without a text layer. Each record was transcribed from those images. The sample below was then re-checked cell by cell against the same rendered pages. Rows were sampled with `random.seed(2026)`.

## Timetable sample (12 rows)

| Source | Section | Day | Periods | Time | Imported subject | Room | Matches PDF |
| --- | --- | --- | --- | --- | --- | --- | --- |
| 5cse.pdf p.4 | D | Wednesday | VI-VII | 14:20–16:10 | Mandatory Course-Yoga | CVR-CR-205 | Yes |
| 5cse.pdf p.4 | D | Thursday | II | 09:25–10:20 | SEPM | CVR-CR-205 | Yes |
| 5cse.pdf p.9 | 9 | Monday | IV | 11:35–12:30 | CRC | EAB 205 | Yes |
| 5cse.pdf p.9 | 9 | Wednesday | V | 13:25–14:20 | Library | EAB 205 | Yes |
| 5cse.pdf p.12 | L | Monday | II | 09:25–10:20 | SEPM | EAB-209 | Yes |
| 5cse.pdf p.12 | L | Wednesday | II | 09:25–10:20 | SEPM | EAB-209 | Yes |
| 5cse.pdf p.12 | L | Wednesday | III | 10:40–11:35 | TOC | EAB-209 | Yes |
| 5cse.pdf p.12 | L | Thursday | III | 10:40–11:35 | CN | EAB-209 | Yes |
| 5cse.pdf p.12 | L | Friday | II | 09:25–10:20 | SEPM | EAB-209 | Yes |
| 5cse.pdf p.12 | L | Friday | V-VI | 13:25–15:15 | Proctoring | EAB-209 | Yes |
| 5cse.pdf p.12 | L | Saturday | III-IV | 10:40–12:30 | Department Activity | EAB-209 | Yes |
| 5eee.pdf p.1 | – | Wednesday | VI-VII | 14:20–16:10 | NCMC | 402 | Yes |

## Calendar sample (10 events, 197.pdf)

| Date(s) | Event | Matches PDF |
| --- | --- | --- |
| 28 Aug | Commencement of V Semester Classes | Yes |
| 14 Sep | Ganesha Chaturthi | Yes |
| 2 Oct | Gandhi Jayanti | Yes |
| 12–13 Oct | Mini project Review I | Yes |
| 22–23 Oct | Evaluation of CCA1 | Yes |
| 29–31 Oct | Internal Assessment | Yes |
| 10 Nov | Balipadyami | Yes |
| 27 Nov | Kanakadasa Jayanti | Yes |
| 16–18 Dec | Internal Assessment 2 | Yes |
| 31 Dec | Last Working Day of V Semester classes | Yes |

## Caveats

- The same person (Claude) did both the transcription and this re-check. A human should spot-check a few rows against the PDFs before the demo.
- On the sheets, sections L and M both print Class Room EAB-209. This is imported as printed.
- Saturdays shaded red without a label on the calendar are not treated as holidays, because the sheet gives no reason for the shading.
