# SDS extraction pipeline

Extracts the trade name (section 1.1), the revision date and the H/EUH hazard statement codes (section 2.2) from Safety Data Sheet (SDS) PDFs, for import into the MDM. Each record carries its source, a review status and the review reasons.

## Sample results

| Input PDF | Trade name | Revision date | Hazard statements | Review status |
| --- | --- | --- | --- | --- |
| `assSDS-120636860.pdf` (Griffon) | `GRF SILICONE S-200 TR CQ 300ML*12 L001` | 15/07/2026 | EUH208, EUH210 | Needs review: hidden text conflicts with the visible trade name |
| `assSDS-123006278.pdf` (Kroon-Oil) | `Kroon-Oil Fuel Optimix 2T` | 21/07/2026 | H224, H304, H315, H336, H411 | Auto-accepted |
| `assSDS-128374293.pdf` (Bison) | `BIS CONTACT KIT TR BD 100ML*6 NLFR` | 20/04/2026 | H225, H319, H336, EUH066 | Needs review: hidden text conflicts with the visible trade name |

**All 9 fields match the golden set; 2 of 3 documents are sent to review.** The trade-name lines of Griffon and Bison contain a hidden name that differs from the page, so the pipeline outputs the visible name as the candidate value and sends both records to review. Checked against the golden set, both names are correct.

[CSV](output/results.csv) · [JSON](output/results.json) · [Full output with source evidence](output/results_full.json) · [Evaluation report](evaluation/evaluation.md)

## Quick start

Run from the repository root with Python 3.12. The default `replay` mode reruns the three samples with the model answers saved in `llm_cache/`; it needs no API key and no system PDF tools.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\Activate.ps1
python -m pip install -r requirements.txt
python -m sds_extract          # rerun the three samples in data/pdf/
python -m pytest               # run the tests
```

`output/results.csv` should hold three records, with `needs_review` set to `True` for Griffon and Bison. Each run on the samples rewrites `output/` and `evaluation/` and adds a log to `logs/`; compare the fields and review status, as the run ID and timestamps change every time. Only auto-accepted records, or records a reviewer has confirmed, should be imported into the MDM.

| Mode | What it does |
| --- | --- |
| `replay` (default) | Reruns with the cached model answers. A PDF without a cached answer gets `llm_error`; the rules result is kept and the record is sent to review. |
| `rules-only` | Rules only, no model call. Without the agreement check between two readings, a record is auto-accepted when all other checks pass. |
| `live` | Calls Gemini and updates the cache; answers can differ from the cached ones. Put your own API key in `.env`, as shown in [`.env.example`](.env.example). |

To process your own PDFs: `python -m sds_extract --mode rules-only --input /path/to/pdfs --out /path/to/results`. When these PDFs are not in the golden set, no evaluation is written and the sample evaluation in the repository stays unchanged.

## Extraction rules

I first checked the pages and the text layer of the three SDSs, then wrote the field requirements down as rules. These are the defaults for this version; the open questions are in the next section.

| Field | Rule |
| --- | --- |
| **Trade name** | Copy the name visible on the page in section 1.1 exactly, including pack sizes; exclude the UFI and other identifiers. In Griffon and Bison the text layer holds a second, covered name: keep the visible value, record the hidden one and send the record to review. |
| **Revision date** | Take only a date explicitly labelled as the revision date, searching page headers and footers too (Kroon-Oil's is in the footer); never the print date or the date of a previous version. Infer the day/month order from unambiguous dates in the same document; if still ambiguous, day first (the usual order in European SDSs). Output `dd/mm/yyyy`; send to review when the date is missing or the dates contradict each other. |
| **Hazard codes** | Take the H and EUH codes in section 2.2 (which can cross a page break) that are in the CLP list, **including supplemental EUH codes by default**, because the brief defines the codes as `H{\d{3}}` or `EUH{\d{3}}`. Exclude component codes from section 3, such as Kroon-Oil's EUH066. |
| **Combined codes and suffixes** | Split `H302+H332` into two codes and remove duplicates, keeping the order of appearance; keep suffixes that exist in the CLP list. |
| **Empty code list** | Use `not_applicable` only when the document says hazard statements do not apply and lists no supplemental code; Griffon lists two supplemental EUH codes, so it is `listed`. When this cannot be determined, use `not_found` and send the record to review. |

## Questions to confirm before production

The answers to these questions would change the output or the evaluation; until then, the rules above apply. The roles under "Ask" are my assumption.

| Question | Current default | What it affects | Ask |
| --- | --- | --- | --- |
| Should supplemental EUH codes be included? Which ones (EUH210, "Safety data sheet available on request", is administrative)? | Included, in the same list as the H codes | The codes of two samples; the expected values in the golden set | Content experts |
| Should the trade name be the article description (with pack size) or the product name? | The full name visible on the page | The trade names of two samples; how the MDM matches products by name | MDM data owner, content experts |
| When the text layer and the page disagree, is the page authoritative? Should the supplier be told? | The page; the record is sent to review | How many records go to review (2 of 3 here); whether a supplier feedback process is needed | Content experts |
| For a first-edition SDS with only an issue date, does the issue date count as the revision date? | No; sent to review | Whether every first-edition SDS needs manual handling | Content experts |
| Should combined codes be split in the MDM? Should suffixes (H350i) be kept? | Split and deduplicated; valid suffixes kept | Search results by code; H350i means "may cause cancer by inhalation" only | MDM data owner, content experts |
| How should the MDM tell "no hazard statements" from "not extracted"? | `hazard_status`: `listed` / `not_applicable` / `not_found` | Whether downstream users read "not extracted" as "safe" | MDM data owner |

## Evaluation

**Purpose:** to measure how the pipeline performs on the target task: run the full pipeline on documents with hand-labelled answers and compare the results with the labels. It answers two questions: are the values right, and is a wrong value stopped before it reaches the MDM? At the end of each run, documents in the golden set are evaluated automatically ([`evaluate.py`](sds_extract/evaluate.py)) and the report is written to [`evaluation/`](evaluation/). After a change to the rules, the prompt or the model, a rerun shows how the results changed.

**Golden set:** I labelled the three fields of the three samples by hand from the PDF pages ([`data/golden/`](data/golden/)). This is version v0 and has not been checked by experts. It is the only way to tell right from wrong: the pipeline's checks can only find suspicious values, and an error that passes every check shows up only in a comparison with the golden set.

**Metrics:** the rules reading, the LLM reading and the combined result (`final` in the report) are each compared with the golden set.

| Metric | Why |
| --- | --- |
| **Field accuracy:** each field separately; for hazard codes also recall (codes missed) and precision (codes added) | One combined score hides which field is wrong, and a missed code is more dangerous than an extra one |
| **Wrong values auto-accepted:** each value is marked right or wrong against the golden set, then checked for whether the pipeline sent it to review | Only auto-accepted or reviewer-confirmed records should go into the MDM, so errors are acceptable only in records sent to review; this count must be 0 |

**Results:** the rules, the LLM and the combined result each get **9/9** fields right, with code recall and precision of 1.0. **No wrong value is auto-accepted:** Griffon and Bison are sent to review for the trade-name conflict, and the only auto-accepted document, Kroon-Oil, has all three fields right. In one live run, the model call failed for two documents with 503 and 429 errors; the pipeline kept the rules result, sent both to review and finished the batch ([log](logs/run_20261209T163820Z_live.jsonl)). Per-field results for each reading are in the [evaluation report](evaluation/evaluation.md). The three samples were also used to study the layouts and write the rules, and only one was auto-accepted, so this evaluation shows only that the pipeline handles these samples as intended; the production error rate has to be measured on independent samples (next step 3).

**Tests:** the golden set can only test what occurs in the samples, and in a normal run the three samples trigger only one review reason, the trade-name conflict. The other checks are covered by tests: each of the 11 review reasons has a case built to trigger it, such as section 2.2 cut short, a model answer not found in the source, or a PDF without a text layer. All these tests pass ([`tests/`](tests/)).

## Pipeline

The main flow is in [`pipeline.py`](sds_extract/pipeline.py), the command line in [`__main__.py`](sds_extract/__main__.py).

1. **Read the PDF** ([`step1_read_pdf.py`](sds_extract/step1_read_pdf.py)): pypdfium2 gives each character's position, drawing order and colour. Text judged hidden is left out of the extracted text but kept for the checks; repeated page headers and footers are kept separately.
2. **Locate** ([`step2_locate.py`](sds_extract/step2_locate.py)): find the date search area, section 1.1, section 2.2 and all of section 2, joining sections that cross a page break.
3. **Extract** ([`step3_extract_rules.py`](sds_extract/step3_extract_rules.py), [`step3_extract_llm.py`](sds_extract/step3_extract_llm.py)): the rules and the LLM each read the input, sharing the reading and location steps. The LLM receives only three parts: the date search area, section 1.1 and section 2.2.
4. **Check and combine** ([`step4_check.py`](sds_extract/step4_check.py)): check formats and source evidence; when both readings run, they must agree for a record to be auto-accepted. Missing evidence, a failed check or a model failure sends the record to review.
5. **Write the output** ([`step5_output.py`](sds_extract/step5_output.py)): simple records, full records with source evidence, and the run log; documents in the golden set are also evaluated ([`evaluate.py`](sds_extract/evaluate.py)).

Repository layout:

```
sds_extract/        pipeline code: step1_ to step5_, pipeline.py, __main__.py, evaluate.py
  helpers/          hazard-code and date parsing
  resources/        prompt, output schema, CLP code list
tests/              unit tests and tests on the sample PDFs
data/pdf/           the three sample SDSs (default input)
data/golden/        hand-labelled expected values
llm_cache/          saved model answers for replay
output/             results: CSV, JSON, full JSON with evidence
evaluation/         evaluation report
logs/               one JSONL log per run
```

## Run details

| Item | This run |
| --- | --- |
| Environment | macOS 15.7 (x86_64), Python 3.12.2; package versions in `requirements.txt` |
| Model | `gemini-3.8-flash`, called through Google AI Studio; the returned model version was also `gemini-3.8-flash` |
| Settings | Default temperature, thinking level `low`, JSON schema output |
| Context window | Limits (Google documentation): 1,048,576 input and 65,536 output tokens; each sample used about 1,700–2,300 input and 210–220 output tokens |
| Prompt | [`extract_v3`](sds_extract/resources/prompt.txt); output structure in [`prompt_schema.json`](sds_extract/resources/prompt_schema.json) |
| Cache key | PDF fingerprint, model ID, prompt version and prompt fingerprint |

Prompt design: each of the three parts is used only for its own field, and one invented example shows the format only. Names and dates are copied exactly as written, hazard codes are returned in standard form, and a missing value is returned as null. The model splits combined codes; the program locates each code in the source text and checks it, so the two readings do not share one parsing step and miss the same code together.

Each call took 134–317 seconds. Logs: [sample replay](logs/run_20261209T191258Z_replay.jsonl) · [successful live run](logs/run_20261209T161839Z_live.jsonl) · [live run with failures](logs/run_20261209T163820Z_live.jsonl) · [rules-only run](logs/run_20261209T191254Z_rules-only.jsonl)

## Limitations and next steps

This version covers only three Dutch, single-column SDSs with a text layer. Scans (without a text layer) are sent to review; complex overlaps, multiple columns and tables can break the section location. Both readings share the section location, so both miss a continuation of section 2.2 that was not included; if a missed code still appears in the located section 2 text and the check recognises it, the pipeline flags `possible_missed_code` and sends the record to review, but if section 2 is also cut short, the check cannot find the missing code. Rules-only mode can auto-accept, and a notation such as `H302/332` can lose a code without sending the record to review. `extract_v3` has one fully successful live run on record.

1. **Wider input coverage:** test scans, two-column layouts and tables first, then choose between OCR, layout analysis and reading the rendered page, based on the failures.
2. **Languages:** sections are found by number, and codes and dates by format, so these steps do not depend on language; labels, month names and phrases such as "not applicable" are kept in lists per language. Each language needs labelled samples, and error rates are tracked per language.
3. **An expert-reviewed evaluation set:** first agree the rules for EUH codes, revision dates and review, then have experts label independently and cross-review. Build this set by stratified sampling over supplier template, language and layout, with extra hard cases; in production, audit auto-accepted records by stratified random sampling and estimate their error rate with a confidence interval.
4. **Stable batch runs:** for the 503 and 429 errors seen here, add call timeouts, retries by error type and resumable batches, then repeat several full live runs.

## AI assistance

- **Me:** decided the extraction rules and edge cases from the requirements (whether EUH codes count, how to handle hidden trade names, how to split codes, whether to keep suffixes); decided the structure and requirements of the prompt; designed the overall architecture and code structure; labelled the golden set by hand; designed the evaluation metrics and methods (field accuracy, wrong values auto-accepted, fault-injection tests); reviewed the code and tests.
- **Claude Code (Claude Opus 5.5):** helped explore the PDF structure and ran small experiments (trying OCR, comparing PDF libraries); drafted the module code, tests and documentation from the agreed design; built test cases for different situations.

How I checked the AI's output:

- I labelled the golden set by hand from the PDF pages, without copying from program or AI output.
- I checked every conclusion about hidden text against the rendered pages. Judging from the text layer alone, the AI first concluded that a white line at the top of each page (article number and name) was invisible; the rendered page showed it printed on a teal banner, so it is visible. The colour rule was changed: text counts as hidden only if it has the same colour as the shape beneath it.
- I questioned edge cases at key steps. For example, I asked what happens when a code in the source is written in another way. It turned out that if the rules and the LLM share one parser, they can miss the same code together without sending the record to review, so the LLM now splits the codes and the program only checks them.
