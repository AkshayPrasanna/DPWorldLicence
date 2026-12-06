# Driving licence reader

Upload a photo or scan of a driving licence. The app reads it with OCR and a vision LLM, fills in an
editable form, shows every value next to the part of the document it came from, and lets you ask
questions about the document. Answers come only from the document, and the app says so when the
document does not state something.

Built for the AI-powered web application take-home. The two fictional sample licences (Maharashtra
and Delhi) are in [`samples/`](samples/).

## What it does

| Requirement | How it is met |
|---|---|
| Licence list (create, read, update, delete) | The home page is the list: every licence you have uploaded in a table (thumbnail, name, number, status, expiry, uploaded) with summary cards (total, saved, drafts, expired or expiring within 90 days), search by name or number, and a Drafts / Saved filter. Open one to review or edit it, delete it from the list or its page (confirmation dialog and toast), or upload a new one. After saving you stay on the page with **Back to all licences** and **Upload another**. |
| One licence, once | The same licence cannot be added twice. The same file again is refused instantly (no model call). A different photo of a licence already in your list is refused by its number (ignoring spaces, punctuation and case), and so is editing a number to one that another licence has. Each refusal offers to open the licence that already exists. Enforced per browser session by a unique database index. |
| Upload a licence | JPG/PNG upload with drag and drop. Type, size and pixel limits are checked client-side for a friendly message and **re-checked on the server**, which is authoritative. |
| Read and extract | Tesseract OCR (text and boxes) plus Gemini vision, which returns schema-constrained JSON. |
| Auto-populate the form | Full name, licence number, date of birth, issue and expiry dates, address, vehicle classes (with per-class dates and notes), issuing authority, and other printed details (guardian name, blood group, restrictions, form reference, validity type). |
| Review and edit | Every field is editable, grouped into Holder, Licence, Vehicle classes and Other details. Each shows a status pill (*Verified · p.1*, *Partly matched*, *Not confirmed*, *Not found*, *Edited*) with the page it was found on, can be reset to the AI reading, and is validated live. A save bar stays in view. Saving records both the AI values and your corrections, and the diff between them. |
| Ask the document | Chat grounded in the document, with `found` / `not found` and clickable source citations. |
| Ask across all your licences (RAG) | A separate **Ask your licences** page answers questions over everything you have saved ("who holds an HMV class?", "which licences expire before 2030?"): hybrid retrieval (embeddings + keywords), exact filters for dates and classes, answers that cite the licences they came from, and a *How this was found* trace. See *Ask your licences* below. |
| Document and data together | Split view. Focusing or hovering a field outlines its source on the image, and clicking a chat citation does the same. |
| Several licences in one image | The sample file puts two licences side by side. The app detects this and asks you to click the licence you want. |

## Tech stack

- **Backend:** Python 3.12, FastAPI, Pydantic v2, SQLAlchemy and SQLite, Pillow, Tesseract (`pytesseract`), RapidFuzz, `google-genai`.
- **Frontend:** React 19, TypeScript, Vite, Tailwind CSS, TanStack Query, react-hook-form with zod. API types are **generated from the backend's OpenAPI spec**, so the UI and the server cannot drift.
- **LLM:** Google Gemini (vision, structured output) and `gemini-embedding-001` for retrieval. Model IDs are configuration, not code.
- **Tests:** pytest (325 backend tests) and Vitest with React Testing Library and MSW (185 frontend tests).

## Architecture

```
Browser (React SPA)
  navigation sidebar (Licences, Ask your licences, Upload, theme) | pages: Licences (list) / Upload / Licence (viewer + [extracted data] [ask the document]) / Ask your licences
      |  /api, JSON + multipart, httpOnly session cookie
FastAPI
  routes (thin) -> services (pure, unit-tested) -> adapters
  image_io    validate, strip metadata, re-encode, crop
  ocr         Tesseract -> numbered lines with word-level boxes
  extraction  Gemini vision + OCR hints -> typed result (one licence, or boxes of several)
  assemble    parse dates, ground each value in the OCR -> status + boxes
  validation  deterministic rules -> errors (block saving) and warnings (must be acknowledged)
  qa          full-document prompt -> { answer, found, citations } -> boxes
  library     RAG across saved licences: index -> filter -> hybrid retrieval -> cited answer
  llm         Gemini wrapper: timeouts, retry with backoff, error mapping, daily call budget
SQLite  (documents, extractions, records, chat messages, library index)     disk: uploaded images
```

**Upload flow:** validate and normalise the image, run OCR, ask Gemini to read it, ground each value
in the OCR text, validate, persist, and return everything the UI needs. The request is synchronous
(about 5-15 s, with a progress state in the UI). If the image holds several licences the response
carries their boxes instead; picking one crops it and runs the same pipeline on the crop.

The pipeline is a set of small pure functions behind an `LlmClient` protocol, so the whole thing is
tested with a scripted fake model and real OCR output from the sample images.

## Setup

**Prerequisites:** Python 3.12, Node 22+, pnpm, and Tesseract (`brew install tesseract`, or `apt install tesseract-ocr`).

```bash
# 1. Backend
cd backend
python3.12 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"
cp ../.env.example .env        # then set GEMINI_API_KEY in backend/.env
uvicorn app.main:create_app --factory --reload --port 8000

# 2. Frontend (second terminal)
cd frontend
pnpm install
pnpm dev                       # http://localhost:5173, proxies /api to :8000
```

Single-port, production-style: `cd frontend && pnpm build`, then run the `uvicorn` command above and open
http://localhost:8000. FastAPI serves the built UI itself.

**Docker:** `docker compose up --build`, then open http://localhost:8000. Put the key in `backend/.env` first.

**No API key?** The app still runs. Uploads open a blank form for manual entry, and chat explains that it is
unavailable. The same fallback happens if Gemini is down, slow or rate-limited.

**Choosing models:** Gemini model names change often. List what your key can use with

```bash
python -c "from google import genai; [print(m.name) for m in genai.Client(api_key='YOUR_KEY').models.list()]"
```

and set `EXTRACTION_MODEL` / `QA_MODEL` in `backend/.env`. The default is `gemini-3.5-flash-lite`: about 8 s per licence and
accurate on the samples (larger models tested were slower, up to ~65 s, which exceeds the 60 s request timeout). A model can
appear in that list and still return `404 ... no longer available to new users` (`gemini-2.5-flash` did for the key this was
built with), so if the UI says "the AI service rejected the request", check the server log: it records Google's reason.
An optional `ESCALATION_MODEL` is tried once if the first answer is unusable or mostly empty.

**Tests and tooling**

```bash
cd backend  && pytest                         # 325 tests, no network needed
cd frontend && pnpm test && pnpm typecheck    # 185 tests
cd backend  && python -m eval.run_eval        # live accuracy eval (needs GEMINI_API_KEY)
# after changing the API:
cd backend  && python scripts/dump_openapi.py ../frontend/openapi.json && cd ../frontend && pnpm gen:api
```

## AI / LLM approach

**Hybrid reading.** Tesseract is deterministic and gives text with pixel positions; the vision model
understands layout and labels, which vary by state ("DL No", "Driving Licence No.", "DOI", "S/D/W of",
"COV"...). Each does what it is good at, and they check each other.

1. **Gemini reads the image**, with the OCR lines supplied as *hints that may be wrong*. A system prompt
   makes it transcribe rather than infer: anything not printed comes back `null`, values are returned
   exactly as printed, and it reports the printed line(s) each value came from. Output is constrained to a
   Pydantic-generated JSON schema at temperature 0.
2. **Grounding.** Each value's printed lines are matched (fuzzy, word-level) against the OCR output. A match
   gives a tight bounding box for the highlight and an independent confirmation: *verified*, *partly
   matched*, or *not confirmed*. "Not confirmed" means OCR could not find it, not that it is wrong,
   because Tesseract is weaker than the vision model on photos and holograms. Multi-line values such as an
   address get one box per line and are only as verified as their weakest line.
3. **Dates are parsed in code, not by the LLM** (day-first by default, with the card's detected order
   respected). Two-digit years are rejected rather than guessed. A date that cannot be parsed stays as
   printed and is flagged for the user.
4. **Validation is deterministic.** Hard errors (unparseable date, birth in the future, expiry before
   issue) block saving. Warnings (expired licence, issued under age 16, unusual licence-number format,
   missing required field) must be acknowledged but do not block, because recording an expired licence is
   legitimate. The *same* validator runs for the live form messages and again on the server at save time.
5. **Resilience.** An unusable model answer is retried once on an optional stronger model. A poor read can
   trigger one escalation. If OCR is down, extraction continues without verification. If the model is
   unavailable, the user gets their document and a blank form.

**Ask the document: full-context prompting.** A licence is a few hundred tokens of text, so every question is
answered from the whole document at once: the image, all OCR lines (numbered `[L07]` so the model can cite
them), and the automatic reading. I chose this over retrieval deliberately: at this size, retrieval adds
moving parts and a way to miss the answer with nothing to gain. Retrieval does earn its place across
*many* licences, which is the next feature.

- The model returns `{answer, found, citations}`. For "not stated" answers (`found: false`) nothing is cited.
- The server resolves cited ids to boxes and **drops any id it never offered**, so a hallucinated citation cannot
  appear. If an answer has no valid citation, the UI says so instead of presenting it as sourced.
- The prompt forbids outside knowledge (no expanding class codes, no inferring nationality, no guessing the state).
- Chat history is stored and replayed **server-side**; the client cannot inject turns. Answers are grounded in the
  AI's reading of the document, not in the user's later edits.

**Ask your licences: retrieval-augmented generation (RAG).** One card always fits in the prompt, so there is nothing to
retrieve and retrieval could only lose information. A *library* of saved licences is different: no single licence holds the
answer to "who holds an HMV class?", and the library keeps growing. So this feature indexes every saved licence, retrieves
the relevant ones for each question, and lets the model answer from only those, citing which licence each fact came from.
It is purely additive: uploading, extracting, editing, saving and the per-document chat are unchanged.

1. **Index.** Each saved licence (the user's *corrected* values) is rendered as plain text and embedded with
   `gemini-embedding-001` (768 dimensions, normalised). One licence is one chunk: splitting a card would separate a date from the
   name it belongs to. Vectors live in SQLite (`library_entries`) and are removed by the database when a licence is deleted.
   Indexing is **lazy**: before answering, entries that are new, changed or missing a vector are (re)embedded in one batch, so
   the save and delete paths know nothing about search and an embedding failure heals itself on the next question.
2. **Plan (only when the library is bigger than the number of licences shown to the model).** Embeddings cannot compare dates
   or count, so the model first turns hard constraints in the question into filters: expiry before or after a date, vehicle
   classes (all required), blood group. The filters are applied **exactly, in code**, and shown to the user. A small library is
   shown to the model in full and this step is skipped.
3. **Retrieve.** Hybrid search: cosine similarity over the embeddings (meaning) and BM25 over the text (exact strings such as a
   licence number, where embeddings are weak), fused by reciprocal rank fusion so no score calibration is needed. The top
   `LIBRARY_TOP_K` licences (default 8) go to the model. Everything is scoped to the browser session in the query itself.
4. **Generate.** The model sees only the retrieved licences, escaped as untrusted data, today's date (for "expired" or
   "expiring"), and how many licences matched and how many it was shown. It returns `{answer, found, citations}`; the server
   **drops citations of licences it was never shown**, and a question the data cannot answer is refused, not guessed.
5. **Be honest about coverage.** The UI says how many licences were searched, labels an answer **partial** when more licences
   matched than could be shown ("Based on the 8 most relevant of 17 matches"), and has a *How this was found* panel with the
   filters, whether the search was semantic or keyword-only, and the ranking.

Degradation: embeddings unavailable gives keyword-only search (and says so); a failed planning call searches the whole
library; an empty library is answered without calling a model; no API key means the page reports that questions are unavailable.

**Library evaluation.** `python -m eval.run_library_eval` builds a library of fictional licences in a throwaway database and asks
questions whose correct answers are *computed from the same data in code* (no hand-labelling): set questions, exact lookups, a
count, and questions the data cannot answer (which must be refused). It scores what retrieval put in front of the model and what
the answer cited, and writes [`backend/eval/library_report.md`](backend/eval/library_report.md). How it went: the first live run on 40
licences scored 91% (11 of 12), and the two weaknesses were real: the filter step could not express "both HMV **and** MCWG" (retrieval
fell back to similarity alone), and the model hedged on "how many?" instead of using the exact count it had been given. Both were
fixed (multi-class filters; telling the model which filters were applied exactly) and a date-phrasing ambiguity ("after 2032") was
clarified in the prompt. The committed report is a fresh **80-licence** library the prompts were not tuned on: 13 of 13. **Caveat:** 13
questions on synthetic data is a small test, and the *question types* were the ones I tuned against. It shows the design works, not a
measured accuracy on real libraries.

**Untrusted text.** OCR text and model transcriptions are treated as data. They are placed inside tagged blocks
with angle brackets escaped, so a card containing `</document>` cannot close the block early. The system prompts
say to ignore instructions found in the document, and structured output limits what an injected instruction can do.

**Evaluation.** `backend/eval/` holds hand-labelled ground truth for both samples (including fields the card does not
print) and Q&A cases (including questions the card cannot answer, such as nationality). `python -m eval.run_eval` runs
the real pipeline and writes `backend/eval/report.md`: per-field accuracy, a separate count of **hallucinated** values
(a field filled in that the card does not print), how many values OCR verified, whether the combined image is detected as
two licences, and Q&A accuracy including refusals. It exits non-zero if the model answers a question the card cannot
answer, and it paces its own calls and waits out rate limits.

**Results** (one live run on `gemini-3.5-flash-lite`, extraction prompt v3, 2026-12-05; full tables in
[`backend/eval/report.md`](backend/eval/report.md)): extraction was correct on all 18 scored fields of each sample with no
hallucinated values, and OCR independently confirmed every extracted value (16/16 and 11/11). Q&A answered 20/20 correctly, including
every question the card cannot answer. The combined image was detected as two licences. **Caveat:** two clean, synthetic specimen
images are a small and easy test set. Treat this as evidence that the pipeline works, not as a measured accuracy on real photos (glare,
skew, wear), where the OCR cross-check and the review step matter more. Running the eval turned up two real defects, both fixed: a prompt
ambiguity that made the model reject two-licence images, and a model that appended `(NT)` to a date.

## Design

- **Information architecture:** a slim navigation sidebar (Licences, Upload, theme) and one page at a time. Real URLs (`/`, `/upload`, `/licences/<id>`) mean the back button, reloads and shared links work, and the server falls back to the app for those paths. The logo, the sidebar and every page's breadcrumb lead back to the list.
- **Design tokens and dark mode:** every colour is a named token (surface, text, line, primary, and a soft/text/border trio per status), defined once for light and once for dark. Dark mode follows the operating system until you choose with the toggle, and is applied before first paint so there is no white flash. Type is Inter (self-hosted, no external requests).
- **Messages stay in view:** validation, warnings, a failed save and the post-save next steps live in the sticky bar at the bottom of the form, never below the fold of a long form.

## Key technical decisions

- **Server-authoritative validation.** The client validates for instant feedback, but the server revalidates everything
  on save, and acknowledging warnings can never bypass an error.
- **One reading, two representations.** `Licence` (value, printed text, boxes, status) is what the UI shows;
  `LicenceValues` (flat strings) is what the user edits and saves. Saving stores the AI values, the corrected values, and the diff.
- **Boxes are fractions (0-1) of the stored image**, so highlights stay correct at any zoom. The stored image is the same
  normalised copy that OCR and the model saw, so coordinates always match.
- **Synchronous upload.** About 5-15 s with a progress state. A job queue would be the production answer; it was not
  worth the complexity here.
- **Basic storage.** Normalised images on local disk behind an `ImageStore` interface (swapping to S3 is one class), metadata
  in SQLite. Unsaved documents expire after 24 hours, and saving signals intent to keep. Deleting removes the file and every row.
- **Uniqueness is a database rule, not just a check.** `documents` has a unique index on `(session_id, licence_key)`, where the key is the licence number with spacing, punctuation and case removed. The API also checks first, so users get a clear message with a link to the existing licence, and the index settles any race between two simultaneous uploads. Documents with no number never collide. The rule is **per browser session**, not global: there are no accounts, and a global rule would stop a second person from uploading the same specimen licence and would reveal what others have uploaded.
- **Existing databases are upgraded on startup** (`app/db/migrate.py`): the column is added, existing documents are given their keys (the saved one wins, otherwise the oldest), and the index is built. Nothing is ever deleted, so any duplicates that predate the rule stay visible for you to delete.
- **Retrieval only where it earns its place.** Per-document Q&A stays full-context; RAG is used across the library, where the answer is spread over many records and grows with them. Indexing is lazy and idempotent, so adding it required no changes to the save, edit or delete flows. Vectors are compared in pure Python (a few hundred 768-number vectors is milliseconds), so there is no vector database or numpy dependency; that is the part to replace first at real scale.
- **Class names are kept exactly as printed** (`LMV`, `MCWG`, with `(NT)` as a note). The app does not expand them to names the
  card does not state.

## Security and privacy

- **Uploads:** the file is opened with Pillow rather than trusting its name or Content-Type. Only JPEG and PNG are accepted.
  Size and pixel-count limits guard against oversized files and decompression bombs. The stored copy is **re-encoded from pixels**,
  which strips EXIF/GPS and any appended payload. Filenames are server-generated and no user-supplied path touches the disk.
- **Access:** documents are scoped to a random httpOnly, SameSite=Lax session cookie. Another browser gets a plain 404. This is
  *not authentication* (there are no accounts); it keeps visitors' documents separate.
- **Abuse and cost:** per-IP and per-session rate limits on upload and chat, and a global daily cap on LLM calls (counted per call, including retries).
- **Library search:** every index query is filtered by the browser session, so one visitor's licences are never retrieved for another. Saved licence text is escaped before it enters a prompt, citations of licences the model was not shown are dropped, and the endpoint shares the chat rate limit and the daily call cap (embedding requests count too).
- **Secrets:** the API key lives only in server environment variables. `.env` is git-ignored.
- **Headers:** strict same-origin CSP for the app, a locked-down CSP for API responses, `nosniff`, frame denial, and HSTS when `COOKIE_SECURE=true`.
- **Privacy:** no document content is logged (ids, timings and error codes only), and error messages never echo input.
  Saved licence values are also sent to Google to be embedded for library search. Note that the Gemini free tier may use submitted content to improve Google's products. Use specimen documents, as the samples are,
  or a paid key.
- **The app does not verify that a licence is genuine.** It reads what is printed.

## Known limitations

- Duplicate detection is per browser session (see above). It matches a licence by its number, so a licence whose number the AI misreads is only caught once the number is corrected. Re-uploading the *identical file* is caught regardless.
- Duplicates that existed before the rule was added are kept, not removed.
- Single JPG/PNG image per upload. No PDF, multi-page, or front and back merged into one record.
- Latin script only (Tesseract `eng`). Tuned and tested on the two Indian specimen layouts; other jurisdictions should extract
  reasonably (the schema has an `other_fields` bucket), but have not been evaluated. The licence-number format check is Indian-specific, and only a warning.
- No authenticity or fraud detection; QR codes and chips are not decoded.
- No accounts. The session cookie separates browsers but is not a security boundary against someone who can steal it.
- SQLite and local disk: single node, no backups, no encryption at rest. Rate limits and the daily budget are in-memory and per process.
- Per-document Q&A is full-context, which would not scale to long documents (the library feature shows the retrieval approach for that).
- **Library search** reads saved *text values* (what you confirmed), not the images. It shows the model at most `LIBRARY_TOP_K` licences, so a question matching more than that gets a partial list, labelled as such (raise `LIBRARY_TOP_K` for fuller lists). Exact filtering covers expiry date, vehicle class and blood group; other aggregate questions rely on the model reading the licences it is shown. Each question stands alone (no conversation memory). Vectors are compared by brute force, which is fine for hundreds or a few thousand licences, not millions.
- Accuracy depends on the model and image quality (glare, skew, low resolution). Values OCR cannot confirm are flagged for review, not silently trusted.
- Free-tier Gemini quotas and "high demand" errors can cause temporary failures. The app retries briefly, then falls back to manual entry.
- Model availability changes over time (see *Choosing models*), so the model names are configuration and may need updating.

## Project layout

```
backend/app/         api/ (thin routes), services/ (pipeline, qa, validation, ...), schemas/, db/, storage/, prompts/
backend/tests/       pytest suite (fake LLM, real OCR on the samples)
backend/eval/        ground truth, scoring, run_eval.py + report.md (extraction), run_library_eval.py + library_report.md (library RAG)
frontend/src/        api/ (generated types + client), lib/ (router, theme), features/{shell,home,licence,documents,upload,viewer,form,chat,library}
samples/             the two fictional licences and the combined image
Dockerfile, docker-compose.yml
```

## AI development tools used

- **Claude Code** (Claude Sonnet 5.5)
- **Gemini API** at runtime for vision extraction, document Q&A, library question planning and answering, and embeddings.
