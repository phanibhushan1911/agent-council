# Agent Council

Web app for running one prompt through multiple OpenRouter models and returning:
- per-model analyzer outputs
- one synthesized final answer (streaming)

Stack:
- Frontend: React + Vite (`/frontend`)
- Backend: FastAPI (`/backend`)

## Features

### Core
- Multi-model analysis with parallel processing
- Real-time streaming via Server-Sent Events (SSE)
- Synthesis and consensus extraction
- Tool calling (web search, URL fetching, calculations)
- Grounded mode with SearXNG source extraction

### Recent Improvements (v0.2.0)
- **Backend**:
  - Retry logic with exponential backoff for rate limits
  - Structured logging with structlog
  - Rate limiting (10 requests/minute)
  - Safe math evaluation (replaces eval with numexpr)
  - Response caching layer
  - Token/cost tracking in analyzer results
  - Enhanced health check endpoints (`/health`, `/health/ready`)

- **Frontend**:
  - Component library (Header, ModelSelector, ModelCard, SourcesPanel)
  - Custom hooks (useTheme, useModels, useKeyboardShortcuts)
  - Loading skeletons with shimmer animation
  - Latency visualization bars
  - Error boundary for graceful error handling
  - Keyboard shortcuts (Cmd/Ctrl+Enter to submit, Escape to close)

## Prerequisites

- Python 3.11+
- Node.js 20+
- OpenRouter API key

## Configuration

Create `.env` in repo root by copying `.env.example`:

```bash
cp .env.example .env
```

Required variables:
- `OPENROUTER_API_KEY` - Your OpenRouter API key

Optional variables:
- `SEARXNG_BASE_URL` - SearXNG instance URL for grounded mode
- `ALLOW_ORIGINS` - CORS allowed origins (default: `*`)

## Running the Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --reload --host 0.0.0.0 --port 8000
```

Health check:
```bash
curl http://localhost:8000/health
curl http://localhost:8000/health/ready  # Detailed dependency checks
```

### Backend Testing

```bash
cd backend
pip install -r requirements.txt
pytest tests/ -v --cov=app --cov-report=term-missing
```

## Running the Frontend

```bash
cd frontend
npm install
npm run dev
```

Open: http://localhost:5173

Vite proxies `/api/*` to backend at `http://localhost:8000`.

### Frontend Testing

```bash
cd frontend
npm install
npm test                 # Watch mode
npm run test:coverage    # Coverage report
```

## Grounded Mode (Optional)

Grounded mode uses web search + source extraction through SearXNG.

```bash
docker compose up -d searxng
```

Set in `.env`:
```
SEARXNG_BASE_URL=http://localhost:8080
```

If not configured/reachable, grounded requests automatically fall back to ungrounded with a warning.

## API Endpoints

| Endpoint | Method | Description |
|----------|--------|-------------|
| `/health` | GET | Basic health check |
| `/health/ready` | GET | Readiness with dependency checks |
| `/api/models` | GET | List available models |
| `/api/council` | POST | Non-streaming council request |
| `/api/council/stream` | POST | Streaming council with SSE |

## Project Structure

```
├── backend/
│   ├── app/
│   │   ├── main.py           # FastAPI app & endpoints
│   │   ├── config.py         # Settings from env
│   │   ├── schemas.py        # Pydantic models
│   │   ├── logging_config.py # Structured logging
│   │   └── services/
│   │       ├── openrouter.py # API client with retry
│   │       ├── council.py    # Core council logic
│   │       ├── tools.py      # Tool calling
│   │       ├── grounding.py  # SearXNG integration
│   │       └── cache.py      # Response caching
│   ├── tests/                # Pytest tests
│   └── requirements.txt
├── frontend/
│   ├── src/
│   │   ├── components/       # React components
│   │   ├── hooks/            # Custom hooks
│   │   ├── types/            # TypeScript types
│   │   ├── api.ts            # API client
│   │   ├── App.tsx           # Main app
│   │   └── styles.css        # Styling
│   ├── vitest.config.ts
│   └── package.json
└── .env.example
```
