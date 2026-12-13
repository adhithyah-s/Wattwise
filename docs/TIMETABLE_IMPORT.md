# Local timetable preview and CSV export

Use this tool from the WattWise project root. It creates local files only. The existing dashboard, setup form, campus database and published demo timetable stay unchanged. Never send a private timetable to an online OCR service.

## Files and inputs

- Use a PDF containing schedule rows only. The size limit is 10,000,000 bytes, 20 pages and 3,000 proposed classes. A parser subprocess has a 90-second timeout. Extremely dense files should be split into smaller schedules.
- Prepare the rooms CSV with the same IDs as the intended analyst setup. Use the existing headers `room,name,type,capacity,idle_kw`. The idle value may be omitted. For a merge, also supply the exact current timetable CSV with `--existing` on both commands.
- The setup validator accepts timetable columns `room,weekday,start,end,department,semester,section,subject,effective_from`. The first four are required. Use local 24-hour times and ISO dates. This tool accepts minute precision.
- Keep the review file and source documents private. They can contain course and room details. Only use documents you are authorized to process. Exclude personal details from input documents and check all OCR output.

## Supported sources

| Input | Handling |
| --- | --- |
| Text PDF with one row per class | Label each column. Room, weekday, start and end are required. Additional supported headings correspond to the setup fields. Do not include instructor names or unrelated tables. |
| Ruled weekly grid with a text layer | Supply `--grid-room LAB01` for a single confirmed room. The first heading is Day or Weekday. Remaining columns use ranges such as 09:00-10:00. Merged adjacent periods can be combined. Classes spanning a break or multiple days require correction. |
| Scanned list of classes | Use the same column layout as the row-based text PDF. Windows English OCR runs locally. The parser tries up to four orientations and five sizes. Check every time and location against the page. The preview proposes room corrections using your inventory and lists any remaining suggestions. An unknown room still blocks export. |
| Published BMSIT CSE and EEE scans | Exact file hashes select pre-existing reviewed transcriptions, marked as such. Page, weekday and period identify the source. Activities with no location and split rooms require explicit review. A changed scan cannot borrow the old transcription. |
| Unrecognized grid scan, handwritten or encrypted file | Use the current CSV path or a supported schedule-only document. New scanned matrices and arbitrary layouts remain outside this first version. |

## What a scan correction means

OCR stands for optical character recognition. It converts an image of a printed schedule into editable text. It can confuse a letter O with a zero or miss a colon between the hour and minutes. The parser reads each row under its column headings and checks which readings agree. The review file keeps the original values of changed fields.

- A four-digit clock such as 0930 can become 09:30. Alternative times must form a complete, valid period on the same printed line and weekday. Conflicting possible periods stay unresolved.
- The room list can resolve a unique difference in spacing or case. More substantial character substitutions need two distinct directly recognized room codes with the same prefix and digit count. An alternative spelling from another read also needs matching evidence. A corrected row cannot serve as a new anchor for another correction.
- Compare the proposed room to *ocr_original* and *ocr_room_readings* where present. Also check *ocr_fields_original*, *ocr_period_original* and *ocr_subject_original*. A room may exist on campus and still be the wrong one for that class.
- Corrections remain in review. Read the warnings, compare every row, approve or exclude each one, and keep the original CSV until you have checked the merged output.

## Local setup

The application virtual environment is unchanged. Optional PDF packages were installed separately in `runtime/phase2/pdf-deps` on this machine. For a fresh machine the following installation command prepares the same local folder. Skip the installation if those packages are already present.

```powershell
.\.venv\Scripts\python.exe -m pip install --target runtime/phase2/pdf-deps -r scripts/requirements-timetable.txt
```

Set the package path in this PowerShell session and create a preview. The commands below assume the source files are already available under the example names. The preview and export destinations must be new files.

```powershell
$env:PYTHONPATH = (Resolve-Path -LiteralPath runtime/phase2/pdf-deps).Path
.\.venv\Scripts\python.exe -B -m scripts.import_timetable preview timetable.pdf --rooms rooms.csv --existing existing.csv --out review.json
```

## Review and export

1. Compare each proposed class with its page. For text and OCR, the cell coordinates use PDF points from the top left of the oriented page. For recognized BMSIT scans, use the printed day and period. Inspect all skipped-line warnings and verify no class is missing.
2. Correct the values in the JSON file. Resolve unknown rooms using the exact IDs in the rooms CSV. Check activities and multiple-location entries. Split confirmed multi-room classes into separate rows when needed. Do not infer a location from the section's home room.
3. Change every `decision` from `review` to `accept` or `exclude`. If a skipped-line warning exists, set `warnings_reviewed` to `true` only after checking the source. Unresolved rows block the entire export.
4. Rerun with the same source CSV files. The export compares their content digest to the preview, validates accepted rows again, skips exact duplicates, checks room conflicts and validates the merged schedule using WattWise's setup rules.

```powershell
.\.venv\Scripts\python.exe -B -m scripts.import_timetable export review.json --rooms rooms.csv --existing existing.csv --out timetable-reviewed.csv
```

For a new schedule omit `--existing existing.csv` in both commands. Use the reviewed CSV through the existing analyst setup workflow only after checking it. The digest protects the supplied files. It cannot verify whether an online campus changed after those files were obtained. No automatic write, upload or approval occurs.

## Reproducing checks

The standard suite includes `tests/test_timetable_import.py`. For additional synthetic PDF checks, run `python -m scripts.check_timetable_pdfs` in an environment containing pdfplumber and ReportLab. It generates three text layouts with 150 distinct rows and a grid with four classes entirely in memory. These fixtures measure extraction on supported generated layouts. They do not establish general accuracy on photographed or handwritten schedules.
