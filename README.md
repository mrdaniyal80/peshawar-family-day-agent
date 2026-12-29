# Peshawar Family Day Agent

**GDG BuildSprint 2026 · Category 4: AI Agents for Local Experiences · Example A: Family Day Agent**

A family tells the agent who is coming, their budget and their needs, and the
agent builds a timed day out in Peshawar around local businesses and their
offers. It checks opening hours, travel time, cost and each offer's real
conditions, compares two complete plans with full calculations, explains its
choice, waits for the family's approval, and replans the afternoon halfway
through the day when it starts raining and a venue closes early.

## How it meets the Category 4 core

| Requirement | Where it happens |
|---|---|
| One request → timed plan, 4+ stops | 5 timed stops (culture → lunch → afternoon → tea/rest → evening treat) with start/end times |
| Check opening hours, travel time, cost, offers | Every candidate is checked against mock hours, a distance/fare model, per-person cost, and offer conditions (min spend, valid hours, min people, kids/grandparent rules). Rejected options are listed with reasons in the UI. |
| Budget + everyone's needs | Hard budget cap with ride-home reserve; young children → kid-friendly stops only; grandparent → low-walking stops + tea/rest break |
| Compare 2 complete plans, explain choice | Plan A "Best Value" vs Plan B "Rich Experience", side by side with totals, spare money, walking load, and an auditable recommendation reason |
| Replan halfway | "Rain starts + next venue closes early" button: completed stops stay done, outdoor stops are swapped for indoor ones, new times/costs shown with a change list |
| Agent, not chatbot | Plans several steps, uses two data sources (places + offers/travel model), changes its plan from what it finds, shows its work step by step, and asks for approval before locking the plan. Nothing is booked or paid. |
| Stretch: Urdu input | English / Roman Urdu / Urdu message parsing (budget, children, grandparent keywords) + Urdu UI toggle |

## Architecture

- `agent.py` — deterministic planning engine over mock data. All numbers
  (times, fares, discounts, totals) come from the engine, never from the LLM.
- `data.py` — 33 mock Peshawar places/offers (culture, food, tea, shopping,
  activities) with hours, cost, walking level, kid-friendliness,
  indoor/outdoor, ratings and offer conditions. **All data is fictional demo
  data created for this event; no real business, price or offer is claimed.**
- `app.py` — Python standard-library HTTP server, listens on `PORT`.
  Endpoints: `/` (UI), `/api/plan`, `/api/replan`, `/api/test`, `/api/health`.
- Gemini layer: when `GOOGLE_CLOUD_PROJECT` is set, the server calls Gemini
  through **Vertex AI Agent Platform (Agent Platform API) with Application
  Default Credentials** — no API key in code — to write a friendly explanation
  of the computed plan. Without cloud config the app still runs fully, so the
  demo never breaks.

## Run locally

```bash
python3 app.py            # http://localhost:8080
python3 -m tests.test_agent
```

No dependencies needed locally (stdlib only).

## Deploy to Google Cloud Run (with event credits)

Claim a credit link first (personal @gmail.com, Incognito window), create a
project on the credit billing account, note the Project ID, then from this
folder in Cloud Shell or your terminal:

```bash
gcloud config set project YOUR_PROJECT_ID

gcloud services enable run.googleapis.com cloudbuild.googleapis.com \
  artifactregistry.googleapis.com aiplatform.googleapis.com

gcloud run deploy peshawar-family-day-agent --source . --region asia-south1 \
  --allow-unauthenticated \
  --set-env-vars GOOGLE_GENAI_USE_ENTERPRISE=1,GOOGLE_CLOUD_PROJECT=YOUR_PROJECT_ID,GOOGLE_CLOUD_LOCATION=global
```

Open the printed URL in an Incognito window to confirm anyone can use it.
Credits expire 12 hours after claiming — record the demo video and take
screenshots while the app is live, and claim the final 29 Dec 10:00 PM link
and switch billing to it so judges can open the app after the deadline.

## Test scenario results (official Example A)

Input: family of five (3 adults, 2 young children), Rs 8,000, grandparent
cannot walk far. Run with `python3 -m tests.test_agent` or the
"Run official test scenario" button / `GET /api/test`.

**Plan A — Best Value (recommended), 5 stops, Rs 8,000 of Rs 8,000:**

| Time | Stop | Travel | Stop cost |
|---|---|---|---|
| 10:28–11:08 AM | Mahabat Khan Mosque Courtyard (Mock) | Rs 820 | Rs 0 |
| 12:38–1:38 PM | Namak Mandi Chapli Kebab House (Mock) | Rs 260 | Rs 3,050 (free naan offer applied) |
| 3:08–4:23 PM | Peshawar Museum (Mock) | Rs 360 | Rs 600 (children free offer applied) |
| 5:23–5:58 PM | Qissa Khwani Kahwa House (Mock) | Rs 380 | Rs 500 |
| 6:38–7:08 PM | Peshawari Ice Cream Corner (Mock) | Rs 380 | Rs 1,000 (buy-2-get-1-kids offer applied) |

**Plan B — Rich Experience, 5 stops, Rs 7,900 of Rs 8,000** (Kids Science
Discovery Centre with grandparents-free offer, Namak Mandi lunch, Mahabat
Khan, kahwa rest, Bagh-e-Naran). The agent recommended Plan A: same stop
count, zero walking load, fully indoor-friendly afternoon.

**Midday replan test** (rain starts, Peshawar Museum closes early):
completed stops kept as done; museum removed; afternoon rebuilt indoors —
Kids Science Discovery Centre 3:16–4:26 PM (Rs 1,400) and kahwa rest
5:32–6:07 PM (Rs 500). **New total Rs 7,990, within the remaining money.**
All automated assertions pass (`ALL TESTS PASSED`), including: 4+ stops,
no high-walking stops, recommended plan within budget, replanned afternoon
fully indoor and within remaining budget.

Known limitation: travel times/fares use a simple mock distance model, not
live maps or weather (stretch items); offer conditions are mock rules.

## Screenshot checklist (per Participant Guide)

Main folder `BuildSprint_MuhammadDaniyal_Category4`, at least 8 screenshots,
numbered, full screen with date/time visible, keys hidden, ZIP under 50 MB:

- `1-credits/` — credit account Active; project linked to it
- `2-build/` — first prompt/plan in AI Studio or Antigravity, 2+ progress
  stages, one problem fixed
- `3-deploy/` — Cloud Run service page with Project ID + URL; Agent Platform
  API page showing requests
- `4-app/` — app open at its Google Cloud URL; test scenario result
  (two plans + replanned afternoon)

## Submission checklist

Deadline **11:59 PM PKT, Tuesday 29 December 2026** via the event form:
name/registered email/category (Category 4), project title + two-sentence
description, tool used (AI Studio or Antigravity), Google Cloud Project ID +
app URL, public GitHub repo with this README, 2–3 minute demo video showing
the app at its Google Cloud URL, and the screenshots ZIP. Test all links in
an Incognito window before submitting.


## Submission links

- Google Cloud Project ID: `fit-scheme-nc62s`
- Live app: https://peshawar-family-day-agent-655725784625.asia-south1.run.app/
- Demo video: https://youtube.com/shorts/B09Ut0uPfAk
- GitHub repository: https://github.com/mrdaniyal80/peshawar-family-day-agent

## Credits

Built for GDG BuildSprint 2026. Python standard library only for the core;
`google-genai` (Google) is used on Cloud Run for the optional Gemini
explanation layer. No other third-party libraries or templates. All mock
data was created for this project.
