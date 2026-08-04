# Cirrus ☁️ — Azure AI Chatbot

> **Project 2 of 4** — Cloud Solutions Architect Portfolio  
> **Cirrus** is a multi-mode AI chatbot deployed on Azure Functions with persistent conversation memory.
>
> **[🚀 Try it live](https://woedem24.github.io/azure-ai-chatbot/)** — no setup required.

[![Deploy to Azure](https://img.shields.io/badge/Azure-Functions-0078D4?logo=microsoftazure)](https://azure.microsoft.com)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python)](https://python.org)
[![Terraform](https://img.shields.io/badge/IaC-Terraform-7B42BC?logo=terraform)](https://terraform.io)

---

## Overview

An AI chatbot demonstrating three Cloud Solutions Architect patterns:

- **Serverless architecture** — Azure Functions (Flex Consumption plan), scales to zero, pay-per-execution
- **Conversation memory** — Cosmos DB serverless, replaying the last 10 messages per conversation
- **Cost-aware AI** — Azure OpenAI GPT-4o with token tracking and cost logging per request

### Bot Modes

Intent is detected by keyword scoring, which selects one of three system prompts.
All three are prompt personas — there is no ticketing system, knowledge base, or
human queue behind them.

| Mode | Trigger | Behaviour |
|------|---------|-----------|
| **Support** | Help requests, errors, billing | Troubleshooting tone, step-by-step answers |
| **Technical** | Azure / architecture questions | Cloud architecture guidance, best practices |
| **Conversational** | General chat | Friendly open dialogue, suggests switching modes |

---

## Architecture

```mermaid
flowchart TB
    U["User<br/>(Web Chat demo / REST API)"]

    subgraph AZ["Azure — provisioned via Terraform"]
        FN["Azure Function App<br/>Flex Consumption · Python 3.12<br/>POST /api/chat · GET /api/health"]

        subgraph CH["ConversationHandler pipeline"]
            direction TB
            ID["1. Intent Detector<br/>keyword → support / technical / conversational"]
            HIST["2. Load history<br/>last 10 messages"]
            AOAI["3. Azure OpenAI GPT-4o<br/>retry + exponential backoff"]
            TC["4. Token Counter<br/>usage + cost per request"]
            SAVE["5. Save user + assistant turns"]
            ID --> HIST --> AOAI --> TC --> SAVE
        end

        COSMOS[("Cosmos DB Serverless<br/>conversations · 90-day TTL")]
        KV["Key Vault<br/>API keys & connection strings"]
        AI["Application Insights<br/>logs · token usage · cost metrics"]
    end

    U -->|"request"| FN
    FN --> ID
    SAVE -->|"response JSON"| U
    HIST <--> COSMOS
    SAVE --> COSMOS
    FN -.->|"reads secrets"| KV
    FN -.->|"telemetry"| AI
```

---

## Tech Stack

| Layer | Service | Why |
|-------|---------|-----|
| Compute | Azure Functions (Flex Consumption) | Current-gen serverless, $0 when idle, auto-scale |
| AI | Azure OpenAI GPT-4o | Azure-native, data stays in the subscription |
| Database | Cosmos DB Serverless | Pay per RU consumed, suits bursty chat traffic |
| Secrets | Azure Key Vault | No secrets in source control; injected at runtime via Key Vault references |
| Monitoring | Application Insights | Request traces, token usage, cost logging |
| IaC | Terraform | Repeatable, auditable infrastructure |
| CI/CD | GitHub Actions | Auto-deploy on push to main |

---

## Cost

> **Note:** this section previously carried a table of monthly cost estimates.
> They were not derived from measurement or from the Azure pricing calculator,
> so they have been removed rather than left to look authoritative. The app
> logs real per-request cost to Application Insights — those figures will
> replace this section once there is enough data to quote honestly.
>
> The pricing constants in `token_counter.py` are also flagged as unverified;
> see `PRICING_LAST_VERIFIED` in that file.

### Cost controls implemented

1. **Flex Consumption Functions over App Service** — no always-on compute; scales to zero
2. **Cosmos DB serverless** — no minimum RU/s reservation, so idle time costs nothing
3. **Conversation window limit** — only the last 10 messages are replayed, capping input tokens
4. **Max tokens capped at 500** — bounds output cost per reply
5. **Message length capped at 2,000 characters** — bounds input cost per request
6. **Rate limiting** — per-IP and global sliding windows on the anonymous endpoint
7. **`maximum_instance_count = 2`** — limiter state is per-instance, so the instance
   cap is what makes the documented rate limit meaningful
8. **TTL on conversations** — Cosmos DB auto-deletes messages after 90 days
9. **Token cost logging** — every request logs estimated cost to Application Insights

---

## Local Development

### Prerequisites
- Python 3.12
- Azure Functions Core Tools v4 (`npm install -g azure-functions-core-tools@4`)
- Azure CLI (`az login`)
- Terraform >= 1.5.0

### Setup

```bash
# 1. Clone
git clone https://github.com/woedem24/azure-ai-chatbot
cd azure-ai-chatbot

# 2. Python environment
python -m venv venv
source venv/bin/activate  # Windows: venv\Scripts\activate
pip install -r requirements-dev.txt   # runtime deps + pytest

# 3. Local settings
cp function_app/local.settings.json.example function_app/local.settings.json
# Edit local.settings.json and fill in your Azure values

# 4. Run locally
cd function_app
func start

# 5. Test
curl -X POST http://localhost:7071/api/chat \
  -H "Content-Type: application/json" \
  -d '{"message": "How do I design a multi-region architecture?", "userId": "test-user"}'
```

### Run tests

```bash
pytest tests/ -v
```

---

## Live Demo — Try Cirrus

**[https://woedem24.github.io/azure-ai-chatbot/](https://woedem24.github.io/azure-ai-chatbot/)**

The demo UI is a zero-dependency, single-file page ([`webchat/index.html`](webchat/index.html)) hosted free on GitHub Pages — message bubbles, intent badges, per-reply token/cost display, health-check status, and persistent session ID. It talks directly to the live Azure Function.

How the demo stays cheap and safe while being publicly accessible:

- `/api/chat` is anonymous **by design** for the demo, but cost exposure is fenced:
  500 max output tokens, 2,000-character input cap, 10-message history window
- **Rate limiting** — per-IP and global sliding windows, plus `maximum_instance_count = 2`
  so the per-instance limiter state can't be multiplied by a large scale-out
- **Conversation IDs are minted server-side** (256-bit CSPRNG) and returned to the
  client. They are bearer capabilities, so they have to be unguessable
- CORS on the Function App only allows the GitHub Pages origin and localhost.
  Note this constrains *browsers* only — it is not a control against direct calls
- App Insights receives per-request cost logs, so abuse shows up in the data

Known limits, stated plainly: the rate limiter holds state in memory per instance,
so it is not a shared counter. A production system would enforce this at the edge
(API Management, Front Door rules, or a shared Redis store).

### Run the UI locally

```bash
# Terminal 1 — run the function with CORS enabled
cd function_app
func start --cors "*"

# Terminal 2 — serve the UI
cd webchat
python -m http.server 8080
# Open http://localhost:8080 (auto-targets localhost:7071)
```

### One-time demo setup

1. `terraform apply` — picks up the CORS rules for the Pages origin
2. Redeploy the function (`func azure functionapp publish func-chatbot-7qvbp8`) — `/api/chat` becomes anonymous
3. GitHub repo → Settings → Pages → Source: **GitHub Actions** — the [`pages.yml`](.github/workflows/pages.yml) workflow publishes `webchat/` on every push to main

---

## Infrastructure Deployment

```bash
cd terraform

# Copy and fill in your values
cp terraform.tfvars.example terraform.tfvars

# Deploy
terraform init
terraform plan
terraform apply

# Note the outputs — you'll need them for local.settings.json
```

---

## Deploy Function to Azure

```bash
cd function_app
func azure functionapp publish <function-app-name-from-terraform-output>
```

---

## Design Decisions

**Why Azure Functions (Flex Consumption) over App Service?**  
For a chatbot with variable traffic (nobody chatting at 3 AM), Functions scale to zero, so idle hours cost nothing — where the cheapest App Service plan bills continuously whether or not anyone is chatting. This project uses the **Flex Consumption** plan — the current-generation serverless SKU that replaces the now-retiring Linux Consumption (Y1). Flex offers faster, more configurable scaling and a per-region memory quota model, while keeping the scale-to-zero, pay-per-use economics. Any cold start is imperceptible in chat UX where users already expect ~1–2 second AI response times.

**Why Cosmos DB serverless over provisioned?**  
Chatbot traffic is bursty and unpredictable. Provisioned throughput requires a minimum reservation (~$24/month for 400 RU/s). At portfolio-scale usage (<100M RUs/month), serverless is always cheaper.

**Why keyword-based intent detection?**  
Keyword scoring is free (no API call) and fast (<1ms), which is the right trade for a demo.
Each intent is scored by how many keywords it matches and the highest wins — first-match-wins
made dictionary order the priority order, so "help me deploy to Azure" was classified as
support. Matching is word-boundary anchored with common inflections, because plain substring
matching fired on "rapid" (contains "api") and "escalate" (contains "scale").

The limits are real: it cannot read context, and a question with no keywords falls back to
conversational. A production system would use a dedicated classifier or a model call.

---

## Monitoring

Application Insights receives, via structured logs from the function:
- Request volume, response times, and failures (automatic)
- Token usage per request
- Estimated cost per request
- Detected intent per request

These are queryable in Logs (KQL) today. There is **no dashboard or workbook
yet** — building one in Terraform is the next piece of work on this project.

---

## Project Roadmap

| # | Project | Status |
|---|---------|--------|
| 1 | Serverless LLM Pipeline | ✅ Complete |
| 2 | **AI Chatbot on Azure** | ✅ Deployed (live on Flex Consumption) |
| 3 | Kubernetes AI Inference Service | Planned |
| 4 | Multi-Region Architecture | Planned |
