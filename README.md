# MPLAD AI Guardian

An explainable Streamlit decision-support MVP for screening MPLADS work recommendation records. It is designed for a hackathon demo and loads the included dataset automatically.

## Quick start (Mac / Windows / Linux)

**Recommended:** Python 3.10–3.12.

```bash
python -m venv .venv
# macOS / Linux
source .venv/bin/activate
# Windows PowerShell: .venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
pip install -r requirements.txt
streamlit run app.py
```

Open the local URL printed by Streamlit (usually `http://localhost:8501`). The included `data/MPLADS.csv` loads automatically. You can replace it using **Data upload** in the sidebar.

Optional AI explanation (requires an API key):
```bash
pip install -r requirements-ai.txt
```
Then create `.streamlit/secrets.toml` containing:
```toml
ANTHROPIC_API_KEY = "your-api-key"
```
Do not share or commit your API key. The dashboard works without it.

## Nigrani Copilot (no API key required)

Open **🛡️ Nigrani Copilot** in the sidebar to ask dataset questions about MPs,
recommended works, exact duplicate-like records, state trends, approvals and risk flags.
It runs locally using pandas and the loaded CSV; no Anthropic/OpenAI API key, paid model
or internet connection is required for these built-in queries.

This is a deterministic data copilot, not a general-purpose generative AI model. It uses
the currently loaded and role-filtered dataset. The bundled data is not a live government
feed and does not include actual payments, contractor invoices or inspection evidence.
Policy/legal eligibility questions require official guidelines to be supplied separately.

## Included data
`data/MPLADS.csv` is a semicolon-delimited file with 60,359 rows and fields for MP, work description, category, state, constituency, implementing/district authority, local area, recommendation date, allocation amount, IDA approval and work status. `data/allocated_limit_for_mps.csv` is also included as a separate allocation-limit reference file.

## Detection signals
- Duplicate-like records: same MP, work, location, date and amount.
- High amount vs similar work: at least ₹10 lakh and at least 3× median for the exact work description (minimum 10 comparable records).
- Zero/missing amount.
- Isolation Forest unusualness: amount and peer-relative amount compared with work, state and category groups; 2% contamination setting.
- Eligibility keyword: descriptions containing terms that require a guideline check. A keyword match is not a legal determination.
- Similar-work cluster: three or more same-MP, same-village, same-work, same-amount recommendations in a month.

A weighted 0–100 score prioritises human review. It is not a fraud probability. Approval backlog is shown separately and measured against the latest recommendation date in the dataset, not today's date.

## MP investigation workflow
1. Open **MP investigation** in the sidebar.
2. Type the first letter(s) of an MP name. The selection list filters by prefix, case-insensitively.
3. Select a name to see the count of recommendations, recommended amount, duplicate copies, duplicate groups, state coverage, status and IDA approval breakdowns.
4. Choose a duplicate group to compare the reference row with later repeated rows and download the MP's records.

The first row in an exact-match group is only the dataset reference occurrence. It is not independently verified as the first sanctioned work. Repeated rows are not proof of duplicate payments. The dataset does not establish ministerial responsibility or personal wrongdoing.

## Validate the build
```bash
python test_detector.py
python -m py_compile app.py detector.py ui.py command_centre.py scorecard.py photo_check.py ai_review.py
```

## Data limitations
This file records recommended allocation amounts and workflow status. It does **not** provide actual expenditure/vendor payments, invoices, contractor payments, sanctioned-vs-paid amounts, or physical inspection evidence. This MVP therefore cannot calculate actual expenditure overruns or prove fraud. Flags are audit leads only. The Isolation Forest has no confirmed fraud labels and has not been validated as a fraud classifier.

## Demo features
- National/state/authority/MP dashboard and ranked alert queue.
- MP investigation directory: type a prefix (for example `N`) to filter names, then inspect an evidence summary and duplicate groups.
- State risk view, AI insights and record-level scorecards.
- Search, filters and CSV exports.
- Optional AI explanation via Anthropic API.
- Nigrani Copilot for local MP/project lookup, duplicate screening and dataset questions (no API key).
- Local work-photo reuse comparison for up to 40 uploaded images.

The role selector is a demonstration filter, not secure role-based access control. Do not use this MVP to make enforcement decisions without independent verification.


### Optional photo-reuse checker (OpenCV)
The main dashboard does not require OpenCV. If you want to enable photo reuse detection, install the optional dependency separately:

```bash
python -m pip install -r requirements-vision.txt
```

Then restart Streamlit. If OpenCV is unavailable, the dashboard remains usable and displays installation instructions in the photo-check section.


### MP profile photographs
MP Investigation attempts to retrieve a likely public portrait from Wikipedia and caches the result for 24 hours. If no confident match is found or internet access is unavailable, it displays initials instead. The official Sansad member directory is linked in the profile. A displayed portrait is an identification aid, not an endorsement.
