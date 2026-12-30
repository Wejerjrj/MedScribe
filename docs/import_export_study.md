# Study 16.1: bringing data in and taking it out (25/10/2026)

## What I looked for (and what I did NOT find)
A web search (English and Hebrew) for the most used private-practice software in Israel: **no independent source**
gives market shares (only commercial pages: Klinix, DOCTOR Clinix, Tipulog… quoted as examples, no ranking). So I
invent no proprietary format. Consequence for the method: a practice coming from old software can almost always get
out of it, at worst, an **Excel/CSV table** of its patients and **PDFs**; that is what MedScribe can read without
depending on a vendor.

## Export (the doctor leaves or keeps a copy)
Options: (a) JSON per patient (already exists); (b) a ZIP of the whole practice; (c) an official format (FHIR).
**Choice: (b)**: a ZIP `medscribe_cabinet_YYYY-MM-DD.zip`:
- `donnees.json`: the whole practice, versioned MedScribe format (`format: "medscribe-cabinet"`, `version: 1`);
- `patients.csv`: identity + permanent record, readable in Excel (UTF-8 with BOM, Hebrew OK);
- one folder per patient: a readable PDF per validated consultation (report, prescription) + the files received;
- `LISEZ-MOI.txt` (read me).
FHIR ruled out: heavy, and no Israeli practice expects it from an export of this kind. No automatic monthly export.
Security: a route protected like the others (2FA, per-doctor isolation), logged (`export`), never any health data in
the logs; the ZIP is built in memory / a temporary file deleted at once.

## Import (the doctor arrives)
**Choice, three doors, from the most reliable to the most flexible:**
1. **MedScribe ZIP/JSON** (an export coming back, or another MedScribe practice): exact restore.
2. **CSV / Excel of the patients** (any software): columns recognised by their title (French, English, Hebrew), a
   preview screen before import, duplicates flagged (same name + date of birth), **columns with no place in MedScribe
   listed to the doctor** ("can we do without them?") before confirming.
3. **Unstructured PDFs/records**: already covered by "received documents" (read by the AI + reviewed by the doctor,
   step 11.10); no new engine in 16.2. An AI reading of a whole old record = an idea kept, needs the lawyer (text sent
   to Anthropic).
Rules: limited size, nothing is written until the doctor has confirmed the preview, everything goes through the same
validations as the form (`PatientIn`), per-doctor isolation, one audit line per import, no imported content is an
instruction for the AI.

## "Examples"
The import screen offers to download an **example file** (CSV of 3 fictional patients, French and Hebrew headers) to
know what to prepare.

## Splitting 16.2 (one sub-step at a time, tests first)
- **16.2a** export of the whole practice (ZIP);
- **16.2b** CSV import of patients (preview, duplicates, ignored columns) + example file;
- **16.2c** import of a MedScribe ZIP/JSON (consultations, files, appointments).
