# Frontend

## Local-first Delivery

This project is now wired for local delivery first.

- End users should primarily run everything locally.
- The preferred local delivery form is: build the frontend once, then let the existing FastAPI backend serve the built files on the same local port.
- Remote browser access remains useful for testing, but it is not the primary user-facing mode.

## First-time Setup

首次使用前端时，先在本目录一次性装完依赖，再开始开发、构建或远程预览。

```bash
cd frontend
npm install
```

## Development

1. Start the FastAPI backend in step1.
2. Run the dev server with `npm run dev`.

The frontend uses `VITE_API_BASE` to target the backend API.

- In development, it defaults to `http://127.0.0.1:8000`.
- In a production build, it defaults to the current page origin, so a backend serving `frontend/dist` will automatically call its own host and port.

## Recommended Local Run

For end users, the cleanest form is single-entry local run:

1. Build the frontend.
2. Start the FastAPI backend.
3. Open `http://127.0.0.1:8000`.

After the frontend is built into `frontend/dist`, the backend root path `/` will serve the built UI directly.

The original manual operations page is still available at `/ops`.

Example build:

```bash
cd frontend
npm run build
```

Example backend start:

```bash
cd step1
uvicorn app.main:app --host 127.0.0.1 --port 8000
```

## Remote Access

The Vite dev server now listens on `0.0.0.0` by default, so it can be opened from another machine in the same network when you need remote testing.

Example Windows backend start:

```powershell
cd step1
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Example Linux backend start:

```bash
cd step1
uvicorn app.main:app --host 0.0.0.0 --port 8000
```

Example frontend start on either Windows or Linux:

```bash
cd frontend
npm run dev
```

If the frontend runs on a different host or port, set these environment variables before starting:

```bash
VITE_API_BASE=http://YOUR_SERVER_IP:8000
VITE_HOST=0.0.0.0
VITE_PORT=5173
FRONTEND_ALLOW_ORIGINS=http://YOUR_CLIENT_IP:5173,http://YOUR_SERVER_IP:5173
```

Then open `http://YOUR_SERVER_IP:5173` from the remote browser.

If the frontend is built and served by step1 on the same origin, you do not need to set `VITE_API_BASE`.

## Cross-platform Notes

- The frontend itself is cross-platform and only requires Node.js 18+.
- The FastAPI backend used by this frontend is also cross-platform on Windows and Linux.
- The existing Step 3 image generation scripts include PowerShell-specific entrypoints, but the frontend and its new API layer do not depend on those scripts at runtime.