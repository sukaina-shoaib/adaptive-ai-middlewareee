# Askly — Adaptive AI Middleware

Askly is a Final Year Project that connects several AI-processing services.
A user enters a prompt or uploads a file, confirms the requested output types,
and receives the **original** and **compressed** execution results side by side.

> Development status: the Kaggle-based demo has been exercised with text,
> code, images, spelling corrections and attachments. These are sample tests,
> not a guarantee that every possible input works.

## How a request travels through Askly

```text
Browser: frontend/index.html, style.css, api.js, app.js
    |
    v
FastAPI gateway: runtime/pipeline_bridge.py
    |
    +--> Input Processing (port 8000)
    |       checks input, files and spelling suggestions
    |
    +--> Intent Detection (port 8001)
    |       proposes requested output types for confirmation
    |
    +--> Context Manager
    |       selects relevant conversation messages and attachments
    |
    +--> Prompt Engineering (port 8080)
    |       builds task groups; Natural/Default text can bypass planning
    |
    +--> Token Compression / SDTC (port 8002)
    |       optimizes prompts and document text with safeguards
    |
    +--> Model Routing (port 8003)
    |       selects the model/provider for each task
    |
    +--> Parallel Dispatch (port 8004)
    |       executes independent tasks; dependent tasks keep order
    |
    v
Browser displays responses, images, progress and compression metrics
```

The gateway can display the original and compressed paths side by side.
When execution inputs are identical, it may execute once and reuse the result.

## Where to find the code

| Folder | Responsibility |
| --- | --- |
| `frontend/` | HTML, CSS, JavaScript and browser interaction. |
| `api_gateway/` | Existing API and service orchestration contracts. |
| `input_processing_layer/` | Input validation, spelling and attachments. |
| `intent_detection_layer/` | Output-type detection. |
| `prompt_engineering_layer/` | Task planning and the fine-tuned model. |
| `token_compression_layer/` | SDTC, document extraction and compression. |
| `model_routing_layer/` | Route selection. |
| `parallel_dispatch_layer/` | Provider calls and execution dependencies. |
| `runtime/` | Connects the layers for the live application. |
| `benchmarks/` | Performance/evaluation scripts. |

### Gateway files

- `runtime/pipeline_bridge.py` — application startup, request state and
  orchestration. Start here when tracing a complete request.
- `runtime/pipeline_helpers.py` — context selection, style checks,
  document extraction/OCR and optional visual compression.
- `runtime/packet_boundary.py` — packet validation and job/group dependencies.
- `runtime/prompt_preview.py` — readable compression previews.
- `runtime/frontend_assets.py` — combines frontend scripts for the existing
  `/app.js` endpoint. See [frontend/README.md](frontend/README.md).

## Running the existing Kaggle demo

The repository contains several independent Python services; it is **not**
a single-script application. Use the existing Kaggle environment and service
startup cells for the dependencies and model assets.

The runtime expects `ASKLY_REPO_ROOT` to point to the clone. The private
demo also needs `ASKLY_UI_PASSWORD`, `ASKLY_SERVICE_KEY` and
`PE_SERVICE_KEY`; model providers require their own API credentials.
Do not commit real keys or passwords.

From the repository root, the gateway's existing launch command is:

```bash
python -m uvicorn pipeline_bridge:app --app-dir runtime --host 0.0.0.0 --port 7860
```

Start and health-check the supporting services before opening the gateway.
A successful Python import alone does not prove the model services are ready.

## Fast regression tests (no GPU needed)

Run these after changing packet handling, prompts, or helper modules:

```bash
python -m unittest discover -s tests -p test_runtime_contracts.py -v
```

The checks cover packet contracts, grouped dependencies, source selection,
output-type confirmation, secure prompt previews, and Natural/Default handling.
They use Python's built-in unittest library and do not call the AI providers.
They do **not** replace a full browser test with the Kaggle services running.

## Safely editing the project

1. Change one layer at a time; keep public JSON contracts and API paths stable.
2. Prefer descriptive docstrings and comments explaining **why** a step exists.
3. Keep trained checkpoints, datasets, evaluation scripts and older compatibility
   modules until their users and import paths have been verified.
4. Check Python syntax, compare outputs, then test through the browser.
5. Test Natural/Default bypass, spelling correction, text+code,
   text+image and at least one document or visual attachment.
6. Never assume reduced tokens mean identical answer quality; compare both
   responses and preserve the original source material.

## Current scope

This cleanup organizes existing, tested behavior. It does not retrain models,
change provider credentials, or promise production deployment readiness.
