# Nigrani AI

Nigrani AI is an explainable screening tool for MPLADS (Members of Parliament Local Area Development Scheme) work recommendations. It helps reviewers decide which records to check first, and why.

## Problem
The dataset has 60,359 recommendations. Checking them one by one is impractical, repeated or similar entries are easy to miss, and a score without reasons is of little use to an investigator.

## Solution
The app cleans the data, applies rules and a machine learning model, compares similar entries and presents each flag with its reason and suggested checks.

## How It Works
1. Load MPLADS records from CSV
2. Clean amounts, dates and text
3. Apply rule checks and Isolation Forest
4. Compare similar works using fuzzy matching
5. Score and rank records for review
6. Investigate, record evidence and export reports

## Features
| Feature | What it does |
|---|---|
| Dashboards | National, state, authority and MP views |
| MP investigation | Search an MP and review their records |
| Similar records | Compares descriptions, locations and amounts |
| Investigation reports | Explains flags and exports PDF |
| Case queue | Ranks cases and tracks their status |
| Lifecycle | Shows recorded project stages and pending approvals |
| Connections | Links MPs, authorities, places and works |
| Field verification | Saves photos and inspection notes |
| Copilot | Answers dataset questions without an API key |
| Public portal | Search without scores or internal notes |

## Detection Signals
| Signal | Condition |
|---|---|
| Exact copy | Same MP, work, location, date and amount |
| High amount | At least ₹10 lakh and 3× the median for similar work (minimum 10 records) |
| Missing amount | Zero or blank |
| Unusual record | Isolation Forest, 2% contamination |
| Eligibility keyword | Term that needs a guideline check |
| Work cluster | Repeated same-village, same-amount works in a month |
| Similar entry | Fuzzy match on description, location and amount |

The 0–100 score sets review priority. It is not a fraud probability.

## Tech Stack
Python, Streamlit, pandas, scikit-learn, Plotly and ReportLab.

## Installation
Python 3.10–3.12 is recommended.

    python -m venv .venv
    source .venv/bin/activate
    pip install -r requirements.txt
    streamlit run app.py

On Windows, activate with `.venv\Scripts\Activate.ps1`.

Run the public portal separately:

    streamlit run public_portal.py

To save cases, set the `NIGRANI_INVESTIGATOR_KEY` environment variable.

Optional extras are listed in `requirements-ai.txt` and `requirements-vision.txt`.

## Project Structure
| File | Purpose |
|---|---|
| `app.py` | Main application |
| `detector.py` | Data cleaning and risk signals |
| `upgrades.py`, `more.py` | Investigation and analysis pages |
| `copilot.py` | Dataset question answering |
| `public_portal.py` | Citizen search |
| `data/` | MPLADS and allocation-limit CSV files |

## Limitations
The data has no actual payments, invoices or inspection evidence, so it cannot prove fraud or cost overruns. Match accuracy has not been measured. District grouping is approximate. The role selector and investigator key are not secure access control. Saved records may be lost on hosted deployments.

## Responsible Use
A flag is a lead for human verification, not a finding of wrongdoing.

## Future Scope
- Measure accuracy on hand-labelled samples
- Add official state and district boundaries
- Add secure user accounts
- Pilot with verified district records
