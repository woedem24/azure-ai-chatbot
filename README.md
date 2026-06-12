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

A production-grade AI chatbot that demonstrates three key Cloud Solutions Architect patterns:

- **Serverless architecture** — Azure Functions (Flex Consumption plan), scales to zero, pay-per-execution
- **Persistent conversation memory** — Cosmos DB serverless, stores full conversation history per user
- **Cost-optimized AI** — Azure OpenAI GPT-4o with token tracking and cost logging per request

### Bot Modes

| Mode | Trigger | Behaviour |
|------|---------|-----------|
| **Support** | Help requests, errors, billing | FAQ lookup, ticket creation, human escalation |
| **Technical** | Azure / architecture questions | Senior cloud architect guidance, best practices |
| **Conversational** | General chat | Friendly open dialogue, routes to specialist modes |

---

## Architecture

```mermaid
flowchart TB
    U["User<br/>(Web Chat demo / Teams / REST API)"]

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
| AI | Azure OpenAI GPT-4o | Enterprise-grade, private networking, Azure-native |
| Database | Cosmos DB Serverless | Pay per RU consumed, perfect for bursty chat traffic |
| Secrets | Azure Key Vault | Zero secrets in code or environment |
| Monitoring | Application Insights | Request traces, token usage, cost metrics |
| IaC | Terraform | Repeatable, auditable infrastructure |
| CI/CD | GitHub Actions | Auto-deploy on push to main |

---

## Cost Analysis

### Monthly estimates (East US, 2026 pricing)

| Usage Level | Active Users | Conversations/day | Est. Monthly Cost |
|-------------|-------------|------------------|-------------------|
| Light (dev) | 1–10 | <20 | ~$45–$70 |
| Moderate (portfolio demo) | 10–50 | 50–100 | ~$80–$130 |
| Production | 100–500 | 500+ | ~$200–$400 |

### Cost optimizations implemented

1. **Flex Consumption Functions over App Service** — No always-on VM. Scales to zero. Saves ~$55/month at light usage.
2. **Cosmos DB serverless** — No minimum RU/s reservation. ~$0.25/million RUs vs ~$24/month provisioned.
3. **Conversation window limit** — Only last 10 messages loaded per request. Caps token input costs.
4. **Max tokens capped at 500** — Prevents runaway output token costs.
5. **TTL on conversations** — Cosmos DB auto-deletes messages after 90 days. Saves storage costs.
6. **Token cost logging** — Every request logs estimated cost to Application Insights for monitoring.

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
pip install -r function_app/requirements.txt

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

- `/api/chat` is anonymous **by design** for the demo, but cost exposure is fenced: 500 max output tokens, 10-message history window, per-request cost logging
- CORS on the Function App only allows the GitHub Pages origin and localhost
- App Insights tracks cost per hour/day — any abuse is visible immediately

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
For a chatbot with variable traffic (nobody chatting at 3 AM), Functions scale to zero and save ~$55/month vs. the cheapest App Service plan. This project uses the **Flex Consumption** plan — the current-generation serverless SKU that replaces the now-retiring Linux Consumption (Y1). Flex offers faster, more configurable scaling and a per-region memory quota model, while keeping the scale-to-zero, pay-per-use economics. Any cold start is imperceptible in chat UX where users already expect ~1–2 second AI response times.

**Why Cosmos DB serverless over provisioned?**  
Chatbot traffic is bursty and unpredictable. Provisioned throughput requires a minimum reservation (~$24/month for 400 RU/s). At portfolio-scale usage (<100M RUs/month), serverless is always cheaper.

**Why keyword-based intent detection?**  
Phase 1 uses keyword matching because it's free (no API call) and fast (<1ms). For a portfolio demo it's sufficient. A production system would upgrade to a dedicated classifier or GPT-based intent detection for higher accuracy on ambiguous inputs.

---

## Monitoring

Application Insights dashboard tracks:
- Request volume and response times
- Error rate and failure types
- Token usage per user and per request
- Estimated cost per hour/day/month
- Intent distribution (support vs technical vs conversational)

---

## Project Roadmap

| # | Project | Status |
|---|---------|--------|
| 1 | Serverless LLM Pipeline | ✅ Complete |
| 2 | **AI Chatbot on Azure** | ✅ Deployed (live on Flex Consumption) |
| 3 | Kubernetes AI Inference Service | Planned |
| 4 | Multi-Region Architecture | Planned |
