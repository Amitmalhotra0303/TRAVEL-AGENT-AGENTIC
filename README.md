# Arya Travel Agent

**AI-powered conversational travel planning and consent-based hotel enquiries**

Arya is a runnable travel-agent MVP that translates conversational preferences into a personalized, day-by-day itinerary and supports safe, user-approved actions. The implementation demonstrates stateful agent orchestration, grounded recommendations, itinerary refinement, and controlled tool execution.

**Submitted by:** Amit Malhotra

## 1. Submission contents

| Deliverable | Description |
|---|---|
| [Arya_Travel_Agent.zip](./Arya_Travel_Agent.zip) | Complete application source code, setup instructions, tests, evaluations and recorded sample transcripts |
| [Arya_Demo.mp4](./Arya_Demo.mp4) | Browser demonstration of itinerary generation, refinement and successful sandbox email execution |
| Architecture note | One-page PDF included at `docs/Architecture_Note.pdf` inside the extracted ZIP |
| Sample conversations | Udaipur and Thailand transcripts, JSON itineraries and captured test email files at `docs/transcripts/` inside the ZIP |

No API key is required to reproduce the scripted demo scenarios.

## 2. Quick start

### Prerequisites

- Docker Desktop or Docker Engine with Docker Compose v2.
- An internet connection for the initial image and dependency downloads.
- Optional: an OpenAI API key for broader natural-language intent extraction.

### Step 1 — Extract the source code

Download `Arya_Travel_Agent.zip` from this repository, then extract it.

On macOS or Linux, from the directory containing the downloaded file:

```bash
unzip Arya_Travel_Agent.zip
cd arya-travel-agent
```

On Windows, use the built-in ZIP extraction option and open a terminal in the extracted `arya-travel-agent` directory.

### Step 2 — Configure the environment

```bash
cp .env.example .env
```

On Windows PowerShell: `Copy-Item .env.example .env`.

The default configuration uses the deterministic demo parser and a local SMTP inbox. To enable LLM-based intent extraction, optionally edit the newly created `.env` file:

```dotenv
OPENAI_API_KEY=your_api_key
OPENAI_MODEL=gpt-4o-mini
PUBLIC_ROUTING=0
```

Keep API keys private and never commit `.env` to version control.

### Step 3 — Run the application

```bash
docker compose up --build
```

Wait until the API, web application and Mailpit services are running.

| Service | Local URL |
|---|---|
| Travel assistant | http://localhost:3000 |
| FastAPI documentation | http://localhost:8000/docs |
| Sandbox email inbox | http://localhost:8025 |
| API health check | http://localhost:8000/health |

To stop the application, press Ctrl+C, then run `docker compose down`. To also delete saved local trip data, run `docker compose down -v` (destructive reset).

## 3. Demo walkthrough

### Domestic trip — Udaipur

Start a new conversation and enter:

> Plan a trip to Udaipur from Delhi.

When asked for additional details, enter:

> 4 days starting 2027-02-12 for 2 travellers, budget ₹60000, relaxed heritage vegetarian food.

Inspect the flight candidates, estimated accommodation and day-by-day itinerary. Use the JSON tab to inspect the structured plan.

Then refine the plan:

> Make day 2 lighter.

The application creates a new itinerary version while preserving the unaffected days.

### International trip — Thailand

Start a new conversation and enter:

> Plan 6 days in Thailand from Delhi for 2 travellers starting 2027-03-10, budget ₹150000, romantic relaxed beach vegetarian food.

Inspect the Phuket recommendations and estimated budget. Select the hotel enquiry action by clicking **Request hotel enquiry** or asking:

> Draft a hotel enquiry email for a deluxe room.

1. Review the exact proposed recipient, hotel, dates, number of guests, room preference and indicative budget.
2. Click **Confirm & send test email** to approve the payload.
3. Inspect the accepted action and audit events.
4. Open the local Mailpit inbox at http://localhost:8025 to see the captured message.

Rejecting the proposal prevents the email from being sent. All messages are directed only to the reserved test recipient `hotel@example.test`; no actual hotel reservation or payment is performed.

Use different future ISO dates if the example dates have passed.

## 4. Architecture overview

```mermaid
flowchart TD
    A[Next.js chat and itinerary UI] --> B[FastAPI gateway]
    B --> C[LangGraph orchestration]
    C --> D[Intent extraction and persistent traveller profile]
    D --> E{Route intent}
    E --> F[Clarify missing preferences]
    E --> G[Rank public source-linked candidates]
    E --> H[Versioned itinerary edit]
    G --> I[Deterministic itinerary and budget validation]
    H --> I
    I --> J[(Persistent SQLite itinerary versions)]
    E --> K[Draft hotel enquiry]
    K --> L[LangGraph interrupt]
    L --> M[Explicit payload-bound user approval]
    M --> N[Policy and atomic idempotency claim]
    N --> O[Local SMTP sandbox]
    N --> P[(Audit events)]
    Q[FastMCP adapter] --> B
```

| Layer | Implementation |
|---|---|
| Frontend | Next.js / React |
| Backend | Python / FastAPI / Pydantic |
| Orchestration | LangGraph with persistent checkpoints and conditional routing |
| Intelligence | Optional LLM JSON extraction; deterministic fallback |
| Recommendation | Heuristic ranking by preference tags and affordability |
| Data | Curated public source-linked travel catalog; optional OSRM routing |
| Persistence | SQLite for trip state, itinerary versions and audit events |
| Actions | Typed hotel enquiry, explicit approval, sandbox SMTP |
| Interoperability | FastMCP stdio server |
| Quality | Pytest, scenario evaluation runner and CI workflow |

The workflow separates language understanding from deterministic decisions. The language model can propose an intent or preference change, but it cannot independently execute an external action. Missing high-impact preferences trigger up to two clarification turns before a draft with stated assumptions is shown.

## 5. Data sourcing and personalization

The demo catalog covers Udaipur and Phuket, with candidate hotels, attractions, restaurants and flight route references linked to public tourism, airline and hotel websites. Preferences such as budget, travel pace, interests and dietary choices are mapped into structured traveller state and used to rank candidates.

Itinerary construction combines preference matching, estimated costs, approximate travel times and time-window checks. The same persisted itinerary powers both the human-readable view and JSON output.

All travel prices are **estimates**, not live supplier quotes. Flight and hotel availability, exact schedules, attraction opening hours and dietary compatibility require verification before travel. See the extracted `docs/SOURCES.md` for provenance and assumptions.

## 6. Action execution and safety

- The agent drafts a typed hotel enquiry from the selected itinerary.
- The exact action payload is saved with a unique identifier and SHA-256 digest.
- LangGraph interrupts the workflow until explicit approval is received.
- The backend checks the session, action ID, payload digest and current itinerary version.
- A transactional claim prevents repeat execution of the same approved action.
- The recipient and SMTP destination are sandbox-restricted.
- Audit events record proposal, consent and outcome.
- Ambiguous delivery failures are marked uncertain rather than automatically resending.

The action result distinguishes actual acceptance by the local SMTP sandbox from simulation, failure and a real reservation. A test email being accepted does not mean the hotel is booked.

## 7. Testing and evaluation

Verification performed on 22 December 2026:

| Check | Result |
|---|---|
| Backend regression tests | 21/21 passed |
| Offline evaluation scenarios | 19/19 passed |
| Frontend production build | Passed |
| Browser end-to-end smoke test | Passed for both demo destinations |
| Actual sandbox SMTP acceptance | Verified |
| MCP initialization and tool listing | Verified |

Docker Compose is supplied but was not executed in the verification environment. Equivalent individual services were used for the end-to-end browser test. The external keyed LLM and optional live OSRM modes were not exercised.

To rerun tests from the extracted project:

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
cd backend
pytest -q
cd ..
python evals/run_evals.py
```

On Windows, activate the environment with `.venv\Scripts\Activate.ps1`.

Full test results, evaluation JSON and verification notes are included inside the ZIP.

## 8. Optional MCP integration

With the backend running and the Python dependencies installed:

```bash
cd backend
python -m arya.mcp_server
```

The MCP server exposes three tools: `create_trip_session`, `plan_or_refine` and `get_trip`. External action approval is handled through the application rather than exposing a direct email execution tool.

See the README inside the ZIP for the complete MCP client configuration and local non-Docker setup.

## 9. Production roadmap

The current implementation prioritizes a safe, reproducible vertical slice. To extend it into a commercial travel platform:

1. Integrate Tripjack and TBO inventory and implement authoritative, itemized supplier pricing and quote expiry.
2. Introduce PostgreSQL for checkpointing and application state, transactional outbox and durable background workers.
3. Add authenticated sessions, user identities, channel linking, RBAC and sensitive-data lifecycle controls.
4. Implement reservation holds, payment-to-booking reconciliation, explicit confirmations and operator approval queues.
5. Expand geographic coverage, verified hours and routing data, and use booking outcomes to improve recommendation ranking.
6. Deploy on AWS with secret management, tracing, cost controls, continuous evaluations and operational alerts.

---

This prototype demonstrates planning, editing and safe sandbox action execution. It does not execute real bookings or payments.
