# CareerPilot AI

CareerPilot AI compares a resume with a target role. The dashboard shows the technical skill match, the source evidence for matches and gaps, resume suggestions, interview questions and a workflow log. You can save an analysis and open it again from the same browser.

## Run locally

Install **Python 3.11 or newer**. Extract the ZIP, open a terminal in the extracted folder, and run:

```bash
cd CareerPilot-AI
python -m venv .venv
```

Activate the virtual environment:

| System | Command |
|---|---|
| Windows PowerShell | `.venv\Scripts\Activate.ps1` |
| macOS or Linux | `source .venv/bin/activate` |

Then install and start:

```bash
python -m pip install -r requirements.txt
python -m uvicorn app:app --reload
```

Open **http://127.0.0.1:8000**. Click **Load sample → Analyze match → Confirm & save**. The sample matches **3 of 5** technical requirements for a **60%** score. Python, SQL and Git match. Docker and PostgreSQL appear as gaps. Open **Saved reports** to verify persistence and **Workflow log** to show the processing stages.

You can paste a resume or upload TXT, text-based PDF or DOCX, then paste a job description. The demo uses a built-in skill catalog and deterministic coaching templates. The FastAPI API and SQLite history work in both modes.

## Enable multi-model AI

1. Copy `.env.example` to `.env`. Generate a stable session secret with `python -c "import secrets; print(secrets.token_hex(32))"` and put it in `SESSION_SECRET`.
2. Configure at least two independent routes. OpenAI and Gemini require their respective API keys and **input and output prices in USD per million tokens** for the selected model. Put those numbers in the matching `*_INPUT_PRICE` and `*_OUTPUT_PRICE` fields. Provider pricing can vary by model, account and request. The app uses the supplied values for budget estimates.
3. For the third route, install Ollama where the backend can reach it, run `ollama pull qwen2.5:7b`, and start the Ollama service. Set `OLLAMA_ENABLED=1`. Override `OLLAMA_BASE_URL` when it runs on a separate private host. Infrastructure cost for Ollama is outside the per-token budget.
4. Restart the app and select **Multi-model AI**. Use fictional sample data for grading. In this mode the backend sends input text to the configured providers. The app removes common email addresses and selected instruction-like lines, but the text may still contain personal details.
5. To compare live models on one synthetic reference case, run `python -m tests.compare_models`. It reports exact match, evidence precision/recall, latency and available token/cost data under the configured budget.

Server variables and provider keys belong in environment configuration. Keep `.env` out of source control. Use a model variant that supports the configured OpenAI-compatible JSON mode and generation parameters.

## Deploy on ByteXL Nimbus

The CA4 brief requires a **ByteXL Nimbus frontend URL**. This ZIP contains the application and a Dockerfile, and was tested locally at the API level. A Nimbus workspace and real provider credentials were unavailable during delivery.

1. Sign in through your university's ByteXL account and open the CA4 Nimbus workspace. Import the extracted project through your workspace's available source import method.
2. From the project root, install `requirements.txt`. Set the start command to `python -m uvicorn app:app --host 0.0.0.0 --port 8000` if your workspace uses port 8000. If Nimbus assigns a different port, use that port. The Dockerfile reads the runtime `PORT` variable.
3. Add `SESSION_SECRET` and provider settings as server-side environment values. Set `COOKIE_SECURE=1` for HTTPS. Set `CAREERPILOT_DB` to a writable, persistent volume and use one application instance with SQLite. If your Nimbus allocation cannot run Ollama, connect to an approved private Ollama endpoint or document the platform limitation.
4. Use the workspace backend deployment flow. Open the generated URL and verify `/health`, the example score, save/reload, and one real multi-model run. Capture the actual live workflow, model comparison and grading evidence. Submit that URL with the report and your instructor's title approval evidence.

Official references: [ByteXL Nimbus](https://bytexl.ai/nimbus), [ByteXL backend deployment overview](https://www.youtube.com/watch?v=upHVe0Z1i24), [OpenAI JSON mode](https://developers.openai.com/api/docs/guides/structured-outputs?api-mode=chat), [Gemini OpenAI compatibility](https://ai.google.dev/gemini-api/docs/openai), [Ollama OpenAI compatibility](https://docs.ollama.com/api/openai-compatibility).

## Project files

| File | Purpose |
|---|---|
| `static/` | Responsive HTML, CSS and JavaScript dashboard |
| `app.py` | FastAPI routes, document extraction, signed session ownership, SQLite and audit |
| `engine.py` | Chunking, provider gateway, prompts, JSON schemas, verification, score and coaching |
| `tests/test_evaluation.py` | Ten CA4 cases and an additional upload test |
| `tests/compare_models.py` | Opt-in live comparison with a synthetic reference |
| `evaluation-results.txt` | Recorded local test output |
| `PROJECT-GUIDE.md` | Architecture, syllabus mapping, evaluation matrix and viva walkthrough |

Run tests with `python -m unittest discover -s tests -v`. The evaluation uses isolated SQLite databases and simulated model replies. Model calls require only the optional configured AI mode or live comparison script.
