# Customer Onboarding Flow

[![License: Commercial](https://img.shields.io/badge/License-Commercial-red.svg)](LICENSE)
[![Node.js 18+](https://img.shields.io/badge/Node.js-18+-green.svg)](https://nodejs.org/)
[![TypeScript](https://img.shields.io/badge/TypeScript-5.3+-blue.svg)](https://www.typescriptlang.org/)
[![MCP Compatible](https://img.shields.io/badge/MCP-Compatible-green.svg)](https://modelcontextprotocol.io/)

Enterprise-grade automated customer onboarding workflow with account creation, personalized welcome emails, plan-based resource provisioning, and internal system notifications. Delivered as an MCP server for seamless integration with CRM and automation platforms.

## Features

- **Multi-Stage Onboarding** — 8-stage pipeline from account creation to full activation
- **User Type Personalization** — Adaptive flows for individual, team, and enterprise users
- **Friction Detection** — Real-time identification of drop-off points and user struggles
- **AI-Powered Welcome** — LLM-generated personalized welcome emails based on customer profile
- **Plan-Based Provisioning** — Automatic resource allocation for free, pro, and enterprise plans
- **Progress Prediction** — ML-based completion time estimation with confidence scoring
- **Recommendation Engine** — Context-aware suggestions to improve onboarding completion
- **MCP Server** — Seamless integration with AI assistants and automation workflows

## Architecture

```
customer-onboarding-flow/
├── src/
│   ├── core.ts            # Onboarding logic, friction detection, personalization
│   ├── workflow.ts        # Workflow orchestration
│   ├── activities/
│   │   ├── index.ts       # Activity implementations (account, welcome, provision, notify)
│   │   └── llm.ts         # LLM integration for personalized content
│   ├── llm.ts             # OpenAI API client
│   ├── mcpServer.ts       # MCP tool definitions and routing
│   └── index.ts           # Express server with SSE transport
├── tests/
├── Dockerfile
└── tsconfig.json
```

### Workflow Pipeline

```
┌──────────────┐    ┌──────────────┐    ┌──────────────┐    ┌──────────────┐
│   Create     │ →  │    Send      │ →  │  Provision   │ →  │   Notify     │
│   Account    │    │   Welcome    │    │  Resources   │    │  Internal    │
│              │    │   (LLM)      │    │              │    │   Systems    │
└──────────────┘    └──────────────┘    └──────────────┘    └──────────────┘
```

## Installation

### Prerequisites

- Node.js 18+
- npm

### Setup

```bash
# Clone the repository
git clone <repository-url>
cd customer-onboarding-flow

# Install dependencies
npm install

# Copy environment configuration
cp .env.example .env
# Edit .env with your credentials
```

### Docker

```bash
docker build -t customer-onboarding-flow .
docker run -p 8080:8080 --env-file .env customer-onboarding-flow
```

## Usage

### Start the Server

```bash
npm run dev
# or
npm start
```

The server starts on port `8080` by default.

### Health Check

```bash
curl http://localhost:8080/health
```

### MCP Integration

Connect via SSE:

- **SSE Endpoint:** `http://localhost:8080/sse`
- **Message Endpoint:** `http://localhost:8080/message`

## API

### MCP Tools

#### `onboard_customer`

Onboards a new customer through the complete workflow: account creation, welcome email, resource provisioning, and system notification.

**Parameters:**

| Parameter | Type | Required | Description |
|-----------|------|----------|-------------|
| `email` | string | Yes | Customer email address |
| `plan` | string | No | Plan type: `free`, `pro`, `enterprise` (default: `free`) |

**Response:**

```json
{
  "configured": true,
  "account": {
    "accountId": "acct_a1b2c3d4",
    "email": "customer@example.com",
    "plan": "pro"
  },
  "welcome": "Dear customer, Welcome to our platform...",
  "resources": {
    "resources": ["workspace", "api_key", "priority_support"]
  }
}
```

## Onboarding Stages

| Stage | Order | Description |
|-------|-------|-------------|
| Account Creation | 1 | Initial account setup |
| Email Verification | 2 | Email confirmation |
| Profile Setup | 3 | User profile completion |
| Onboarding Tour | 4 | Guided product walkthrough |
| First Action | 5 | Initial product engagement |
| Integration Setup | 6 | API and third-party connections |
| Team Invitation | 7 | Collaborative workspace setup |
| Completed | 8 | Full activation |

## User Type Profiles

| Type | Stages | Expected Time | Priority |
|------|--------|---------------|----------|
| Individual | 5 stages | 3 days | Engagement |
| Team | 6 stages | 5 days | Collaboration |
| Enterprise | 7 stages | 10 days | Integration |

## Friction Detection

The system detects and categorizes friction points:

| Pattern | Severity | Recommendation |
|---------|----------|----------------|
| Repeated Failure | 7/10 | Provide guided assistance |
| Long Dwell Time | 6/10 | Offer contextual help |
| Back Navigation | 4/10 | Simplify current step |
| Abandonment Risk | 9/10 | Trigger re-engagement flow |
| Step Skipping | 3/10 | Defer and follow up later |

## Plan-Based Provisioning

| Plan | Resources |
|------|-----------|
| Free | workspace, api_key |
| Pro | workspace, api_key, priority_support |
| Enterprise | workspace, api_key, priority_support, sso, dedicated_account_manager |

## Environment Variables

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `PORT` | No | `8080` | Server port |
| `OPENAI_API_KEY` | Yes | — | OpenAI API key for welcome emails |
| `OPENAI_BASE_URL` | No | `https://api.openai.com/v1` | OpenAI API base URL |
| `OPENAI_MODEL` | No | `gpt-4o-mini` | OpenAI model for generation |

## Testing

```bash
npm test
```

## License

MIT License. See [LICENSE](LICENSE) for details.
