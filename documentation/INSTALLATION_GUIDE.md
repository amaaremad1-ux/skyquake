# SKYQUAKE X — Installation Guide

> Complete installation instructions for SKYQUAKE X.

## 1. Prerequisites

| Dependency | Version | Notes |
|---|---|---|
| Python | 3.12+ | Required for backend |
| Node.js | 18+ | Required for frontend |
| npm | 9+ | Comes with Node.js |
| PostgreSQL | 15+ | Optional; SQLite used by default |
| Docker | 24+ | Optional for containerized deployment |

## 2. Quick Start (Development)

### 2.1 Clone and Setup

```powershell
cd e:\
git clone <repository-url> skyquake-x
cd skyquake-x
```

### 2.2 Backend Setup

```powershell
cd backend
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
cd ..
cd backend
python -m backend.main
```

Server runs at http://127.0.0.1:8000 (OpenAPI docs: http://127.0.0.1:8000/api/docs)

### 2.3 Frontend Setup

```powershell
cd e:\sky\frontend
npm install
npm run dev
```

Frontend runs at http://localhost:5173

## 3. Database Setup (Default: SQLite)

### 3.1 SQLite (Development)
The application uses SQLite by default. No additional setup required.

### 3.2 PostgreSQL (Production)
1. Install and start PostgreSQL.
2. Create a database: `createdb skyquake`
3. Set `database_url` in `.env`.
4. Run schema creation via the application startup (auto-migrate).

## 4. Environment Variables

Create a `.env` file in the backend root:

```
APP_NAME=SKYQUAKE X
APP_VERSION=0.9.0
ENVIRONMENT=development
DATABASE_URL=sqlite:///data/skyquake.db
SECRET_KEY=your-secret-key-here
CORS_ORIGINS=http://localhost:5173
LOG_LEVEL=INFO
```

## 5. Running Tests

```powershell
cd e:\sky
python -m pytest tests/ -v
```

## 6. Building the Frontend for Production

```powershell
cd e:\sky\frontend
npm run build
```

The compiled files are in `frontend/dist/`. The backend will serve these when present.

## 7. First Run Checklist

- [ ] Backend starts and health check returns 200
- [ ] Frontend builds successfully
- [ ] App opens directly as Local Administrator (no login; `AUTH_REQUIRED=false`)
- [ ] Demo credentials still present in `data/demo_credentials.txt` for `AUTH_REQUIRED=true` mode
- [ ] 24 laboratories accessible
- [ ] At least one event visible in the event explorer
