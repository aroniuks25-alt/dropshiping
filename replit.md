# DropShip Manager

## Overview

A full-stack dropshipping management platform with a Python FastAPI backend and a React frontend dashboard.

## Stack

- **Monorepo tool**: pnpm workspaces
- **Node.js version**: 24
- **Package manager**: pnpm
- **TypeScript version**: 5.9
- **Frontend**: React + Vite (artifacts/dropship-dashboard)
- **Backend**: Python FastAPI (artifacts/dropship-api)
- **Database**: PostgreSQL (direct psycopg2 connection)
- **API codegen**: Orval (from OpenAPI spec)
- **Frontend state**: React Query (@tanstack/react-query)

## Structure

```text
artifacts-monorepo/
├── artifacts/
│   ├── dropship-dashboard/     # React + Vite frontend (serves at /)
│   ├── dropship-api/           # Python FastAPI backend (serves at /api)
│   │   ├── main.py             # FastAPI app with all routes
│   │   ├── database.py         # DB connection, schema init, seed data
│   │   └── requirements.txt    # Python dependencies
│   ├── api-server/             # TypeScript Express (routing config only)
│   └── mockup-sandbox/         # Design prototyping canvas
├── lib/
│   ├── api-spec/               # OpenAPI spec + Orval codegen config
│   ├── api-client-react/       # Generated React Query hooks
│   ├── api-zod/                # Generated Zod schemas from OpenAPI
│   └── db/                     # Drizzle ORM (unused - app uses psycopg2)
└── scripts/                    # Utility scripts
```

## Features

- **Dashboard**: Revenue charts, order status breakdown, low stock alerts, recent orders
- **Products**: Full CRUD with SKU, pricing, margin, stock tracking, supplier association
- **Suppliers**: Manage supplier contacts, countries, and linked products
- **Orders**: Order lifecycle management (pending → processing → shipped → delivered/cancelled)

## Python API

The backend is a FastAPI app at `artifacts/dropship-api/main.py`.

- Runs on port 8000
- Routed at `/api` via the proxy
- Uses PostgreSQL via psycopg2-binary
- Auto-initializes schema and seeds sample data on startup

Start command: `bash -c 'cd /home/runner/workspace/artifacts/dropship-api && uvicorn main:app --host 0.0.0.0 --port 8000 --reload'`

## API Endpoints

- `GET /api/healthz` — health check
- `GET/POST /api/products` — list / create products
- `GET/PUT/DELETE /api/products/:id` — get / update / delete product
- `GET/POST /api/suppliers` — list / create suppliers
- `GET/PUT/DELETE /api/suppliers/:id` — get / update / delete supplier
- `GET/POST /api/orders` — list / create orders
- `GET/PUT/DELETE /api/orders/:id` — get / update / delete order
- `GET /api/dashboard/summary` — key metrics
- `GET /api/dashboard/recent-orders` — recent orders feed
- `GET /api/dashboard/low-stock` — low stock products
- `GET /api/dashboard/order-status-breakdown` — status counts
- `GET /api/dashboard/revenue-by-month` — monthly revenue

## Development

- `pnpm --filter @workspace/api-spec run codegen` — regenerate API client from OpenAPI spec
- `pnpm --filter @workspace/dropship-dashboard run dev` — run frontend dev server
