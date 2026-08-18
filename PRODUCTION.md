# customer-onboarding-flow

Automated customer onboarding with account creation and provisioning

## Quick Start

```bash
npm install
cp .env.example .env
# Edit .env with your credentials
npm run dev
```

## Environment Variables

| Variable | Required |
|----------|----------|
| `OPENAI_API_KEY` | Required |

Copy `.env.example` to `.env` and fill in values.


## Tools

- **create_account** — Create customer account
- **provision** — Provision resources based on plan
- **send_welcome** — Send welcome email

## Docker

```bash
docker build -t customer-onboarding-flow .
docker run -p 8080:8080 --env-file .env customer-onboarding-flow
```

## Health Check

```bash
curl http://localhost:8080/health
```

## API

Connect via MCP protocol:
- **SSE endpoint:** `http://localhost:8080/sse`
- **Message endpoint:** `http://localhost:8080/message`

## License

MIT
