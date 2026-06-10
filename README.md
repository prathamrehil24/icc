# ICC XML v1 to v2 Conversion System

> **AI-powered conversion pipeline for ICC building code documents**  
> Transform XML v1.0 (XHTML/ePub) to XML v2.0 (ICC semantic schema) with Claude Sonnet 4

[![Python](https://img.shields.io/badge/Python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![FastAPI](https://img.shields.io/badge/FastAPI-0.111+-green.svg)](https://fastapi.tiangolo.com/)
[![Poetry](https://img.shields.io/badge/Poetry-1.8+-purple.svg)](https://python-poetry.org/)
[![React](https://img.shields.io/badge/React-18+-61DAFB.svg)](https://reactjs.org/)
[![Tests](https://img.shields.io/badge/Tests-215%20passing-brightgreen.svg)](#)
[![Coverage](https://img.shields.io/badge/Coverage-86%25-brightgreen.svg)](#)

**🎉 Current Status**: Production-ready — Full pipeline + JWT auth + 3-tier user management + analytics dashboard. See [PROGRESS.md](PROGRESS.md) for details.

---

## 📋 Quick Start for New Sessions

**If you're an AI agent picking up this project, read these files first:**

1. **[.aicontext](.aicontext)** - Quick reference guide (start here!) - 3-5 min
2. **[guides/DEVELOPMENT.md](guides/DEVELOPMENT.md)** - Project status & roadmap - 10-12 min
3. **[PROGRESS.md](PROGRESS.md)** - Session-by-session changelog - 3-4 min
4. **[docs/Project_Overview_Architecture.md](docs/Project_Overview_Architecture.md)** - Complete architecture - 30-45 min

**Need to navigate all docs?** See **[DOCUMENTATION_MAP.md](DOCUMENTATION_MAP.md)** for complete documentation guide.

Then continue from "Next Steps" in [PROGRESS.md](PROGRESS.md).

---

## 🎯 What This Does

Converts ICC building code documents (IBC, IMC, IPC, IRC, etc.) from:

- **From**: XML v1.0 (XHTML/ePub-based format)
- **To**: XML v2.0 (ICC semantic schema with 268+ Schematron validation rules)

**Why AI?** Some conversions require semantic understanding:
- Determining correct `<level-N>` and `role` attributes
- Detecting list types (disc, custom, none)
- Classifying tables (formal vs informal, role="code")
- Identifying correlated content and where-lists

---

## 🏗️ Architecture

**6-Stage Pipeline** (orchestrated by LangGraph + Claude Sonnet 4):

```
XML v1.0 → Parse → Normalize → Classify (AI) → Transform → Enrich (AI) → Validate → XML v2.0
```

**Stack**:
- **Backend**: Python 3.11 + FastAPI + SQLAlchemy (async) + lxml + Anthropic SDK
- **Frontend**: React 18 + TypeScript + Vite
- **AI**: GPT-5 Mini via proxy (~$0.01-$0.20 per conversion)
- **Auth**: JWT (python-jose) + 3-tier roles (super_admin / admin / user)
- **Database**: SQLite (async) — jobs, users, activity events
- **Cost Tracking**: Per-user token/spend tracking; spend limits on admin accounts
- **Classification Cache**: Smart caching to avoid re-paying for AI on same files
- **Validation**: XSD v1.29.04 + Schematron BC01.00.07 (268+ rules)
  - See [docs/XSD_SCHEMATRON_VALIDATION_GUIDE.md](docs/XSD_SCHEMATRON_VALIDATION_GUIDE.md) for details

See [docs/Project_Overview_Architecture.md](docs/Project_Overview_Architecture.md) for complete details.

---

## 🚀 Setup Instructions

### Prerequisites

- **Python 3.11+** (required)
- **Poetry 1.8+** (required)
- **Node.js 18+** (for frontend, optional)
- **Anthropic API key** (required for AI features)

### 1. Clone and Navigate

```bash
cd /home/arunkumart/Desktop/LCS/ICC/XML1-2
```

### 2. Set Up Python Environment

```bash
# Install dependencies with Poetry (uses Python 3.11)
poetry install

# Activate virtual environment
poetry shell
```

### 3. Configure Environment

```bash
# Copy environment template
cp .env.example .env

# Edit .env and add your company proxy credentials
nano .env  # or vim, code, etc.
```

**Required variables**:
```bash
OPENAI_API_KEY=your_company_proxy_api_key_here
OPENAI_BASE_URL=https://your-company-proxy.example.com/v1
AI_MODEL=claude-4-sonnet-20250514
```

### 4. Schema Files ✅ Already Included

Schema files are bundled in `backend/schemas/`:
- `backend/schemas/icc-schema.xsd` (v1.29.04) — XSD structural validation
- `backend/schemas/bc-schematron.sch` (BC01.00.07) — Schematron business rules

### 5. Run Backend ✅

```bash
# From project root
cd backend

# Development server with hot reload
poetry run python app/main.py

# Or use uvicorn directly:
poetry run uvicorn app.main:app --reload --port 8000

# Visit: http://localhost:8000/docs (Swagger UI)
# Visit: http://localhost:8000 (API info)
```

**Test the API**:
```bash
# Health check
curl http://localhost:8000/api/health

# Convert a file (requires XML file)
curl -X POST http://localhost:8000/api/convert \
  -F "file=@xmlv1-sample.xml" \
  -F "enable_validation=true"

# Returns: {"job_id": "...", "status": "pending", "message": "..."}

# Check status
curl http://localhost:8000/api/status/{job_id}

# Download converted file
curl http://localhost:8000/api/download/{job_id} -o output.xml

# NEW: Get conversion logs
curl http://localhost:8000/api/logs/{job_id}

# Validate an XML file
curl -X POST http://localhost:8000/api/validate \
  -F "file=@output.xml"

# Returns validation report with XSD and Schematron results

# NEW: View token usage and costs (included in job response)
curl http://localhost:8000/api/jobs/{job_id} | jq '.statistics.cost_report'

# NEW: Manage classification cache (save AI costs!)
curl http://localhost:8000/api/cache/list
python3 manage_cache.py list

# NEW: WebSocket real-time progress (use wscat or browser)
wscat -c ws://localhost:8000/api/ws/{job_id}
```

### 6. Run Frontend ✅

```bash
# Navigate to frontend directory
cd frontend

# Install dependencies (first time only)
npm install

# Configure environment (optional - defaults to http://localhost:8000)
echo "VITE_API_URL=http://localhost:8000" > .env

# Development server with hot reload
npm run dev

# Visit: http://localhost:5174 (or 5173 if available)
```

**Frontend Features**:
- ✅ Drag-and-drop file upload
- ✅ Real-time progress tracking (WebSocket + polling)
- ✅ Status display (pending → processing → completed/failed)
- ✅ Conversion statistics (elements, nodes, errors, warnings)
- ✅ Download converted files
- ✅ Error handling and user feedback
- ✅ Modern responsive UI with gradient header
- ✅ **NEW**: WebSocket real-time progress (0-100%)
- ✅ **NEW**: Live stage indicator (parsing → classifying → transforming)
- ✅ **NEW**: Expandable log viewer with auto-scroll
- ✅ **NEW**: Color-coded log levels (INFO, WARNING, ERROR)
- ✅ **NEW**: Immediate error visibility with stack traces

**Using the UI**:
1. Drag an XML v1.0 file onto the upload area (or click to browse)
2. Optional: Enable validation toggle for XSD/Schematron checks
3. Click "Convert File" button
4. Watch real-time progress:
   - Progress bar (0-100%)
   - Live stage updates (parsing → classifying → transforming)
   - Click "View Logs" to see detailed conversion logs
5. When complete, click "Download Converted File"
6. Click "Start New Conversion" to upload another file

**Performance Notes**:
- Only structural nodes (chapters, sections, tables) are classified by AI
- Typical conversion: ~1,500 structural nodes (from 480K+ total nodes)
- Processing: ~75 API batches, 30-60 seconds
- 30-minute timeout protection prevents system hangs
- Cost: ~$0.01-$0.20 per conversion (Claude Sonnet 4: $3/1M input, $15/1M output)
- Model: `claude-4-sonnet-20250514` via company proxy
- Cost Tracking: Automatic JSON reports + CSV log for budget monitoring

**Browser Performance**:
- Optimized polling: 5-second intervals (prevents hanging)
- Memory limits: 50MB max responses, 500KB max logs
- Retry protection: Max 10 failed attempts before stopping
- No auto-refresh on logs (manual refresh available)
- Proper cleanup prevents memory leaks
- Responsive UI even with large XML files

---

## � Cost Optimization

The system includes smart cost-saving features:

### Automatic Cost Tracking
- Every conversion tracked: tokens used, API calls, total cost
- JSON reports: `backend/outputs/costs/{job_id}_cost_report.json`
- CSV log: `backend/outputs/costs/conversion_costs.csv`
- View: `python3 test_cost_tracking.py`

### Classification Cache (Saves Money!)
- **Problem**: AI classification costs $0.01-$0.20 per file
- **Solution**: Cache results, reuse on re-upload = $0.00!
- **Identified by**: SHA256 hash of content (not filename)
- **Automatic**: Enabled by default

**Manage cache:**
```bash
# List cached files
python3 manage_cache.py list

# Delete specific cache
python3 manage_cache.py delete <key>

# View via API
curl http://localhost:8000/api/cache/list
```

**Documentation:**
- 📖 Complete guide: [guides/CACHE_MANAGEMENT.md](guides/CACHE_MANAGEMENT.md)
- 📋 Quick reference: [guides/CACHE_QUICK_REFERENCE.md](guides/CACHE_QUICK_REFERENCE.md)

### AI Accuracy & Learning
- **Current accuracy**: ~85-90% (LLMs are probabilistic, not perfect)
- **Improvement methods**: Few-shot learning, RAG, human validation
- **No model retraining needed!** Works via prompt engineering

**How to improve:**
```bash
# See demonstration
python3 demo_few_shot_learning.py

# Full guide
cat guides/AI_LEARNING_AND_ACCURACY.md
```

**Key insight:** You can't retrain Claude (it's Anthropic's model), but you CAN improve accuracy to 95%+ by adding examples to prompts and building a golden dataset.

📖 **Complete guide**: [guides/AI_LEARNING_AND_ACCURACY.md](guides/AI_LEARNING_AND_ACCURACY.md)

---

## �📁 Project Structure

```
ICC/XML1-2/
├── README.md                 ← You are here
├── guides/                   ← Learning & reference materials
│   ├── DEVELOPMENT.md        ← Project status & roadmap
│   ├── AI_LEARNING_AND_ACCURACY.md  ← AI concepts
│   ├── CACHE_MANAGEMENT.md   ← Cache system guide
│   └── SESSION_*_SUMMARY.md  ← Historical reports
├── PROGRESS.md               ← Session changelog
├── .aicontext                ← AI agent quick reference
├── pyproject.toml            ← Python dependencies
├── .env.example              ← Environment template
│
├── docs/
│   └── Project_Overview_Architecture.md
│
├── backend/                  ← Python backend (FastAPI)
│   ├── app/
│   │   ├── main.py           ← FastAPI entry point
│   │   ├── api/              ← REST endpoints
│   │   ├── core/             ← Config, logging
│   │   ├── models/           ← Pydantic models
│   │   ├── pipeline/         ← Conversion stages
│   │   │   ├── parser.py     ← Stage 1: Parse
│   │   │   ├── normalizer.py ← Stage 2: Normalize
│   │   │   ├── classifier.py ← Stage 3: AI Classify
│   │   │   ├── transformer.py← Stage 4: Transform
│   │   │   ├── enricher.py   ← Stage 5: AI Enrich
│   │   │   └── validator.py  ← Stage 6: Validate
│   │   ├── services/         ← Business logic
│   │   └── utils/            ← Helpers, cost tracking
│   ├── outputs/costs/        ← Token usage & cost reports
│   └── tests/                ← Test suite
│
├── frontend/                 ← React frontend
│   ├── .env                  ← Environment config
│   ├── package.json          ← npm dependencies
│   ├── vite.config.ts        ← Vite configuration
│   ├── tsconfig.json         ← TypeScript config
│   └── src/
│       ├── main.tsx          ← Entry point
│       ├── App.tsx           ← Main app component
│       ├── App.css           ← App styles
│       ├── index.css         ← Global styles
│       ├── types/
│       │   └── api.ts        ← TypeScript interfaces
│       ├── services/
│       │   └── api.ts        ← API client (axios)
│       ├── hooks/
│       │   └── useJobStatus.ts ← Job polling hook
│       └── components/
│           ├── FileUpload.tsx    ← Upload component
│           ├── FileUpload.css    ← Upload styles
│           ├── JobProgress.tsx   ← Progress component
│           └── JobProgress.css   ← Progress styles
│
├── backend/schemas/          ← XSD + Schematron (bundled)
│   ├── icc-schema.xsd        ← v1.29.04 ✅
│   └── bc-schematron.sch     ← BC01.00.07 ✅
│
├── samples/                  ← Test files
│   ├── xmlv1-sample.xml
│   └── xmlv2-sample.xml
│
├── uploads/                  ← Input files (gitignored)
└── outputs/                  ← Output files (gitignored)
```

---

## 🔧 Development Commands

### Backend

```bash
# Run development server
poetry run uvicorn app.main:app --reload --port 8000

# Run tests
poetry run pytest

# Run tests with coverage
poetry run pytest --cov=app --cov-report=html

# Type checking
poetry run mypy app/

# Code formatting
poetry run black backend/
poetry run isort backend/

# Linting
poetry run ruff backend/
```

### Frontend

```bash
cd frontend

# Development server (hot reload)
npm run dev

# Build for production
npm run build

# Preview production build
npm run preview

# Type check
npm run tsc

# Clean build artifacts
rm -rf dist node_modules
npm install
```

---

## 📖 API Documentation

### Endpoints

**Once backend is running**, visit:
- **Swagger UI**: http://localhost:8000/docs
- **ReDoc**: http://localhost:8000/redoc

### Main Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/convert` | Upload XML v1.0, trigger conversion |
| GET | `/api/status/{job_id}` | Check conversion progress |
| GET | `/api/download/{job_id}` | Download XML v2.0 + images (ZIP) |
| POST | `/api/validate` | Validate XML v2.0 against schema |
| GET | `/api/health` | Health check |

### Example: Convert File

```bash
# Upload and convert
curl -X POST "http://localhost:8000/api/convert" \
  -H "accept: application/json" \
  -H "Content-Type: multipart/form-data" \
  -F "file=@xmlv1-sample.xml"

# Response:
{
  "job_id": "abc123",
  "status": "processing"
}

# Check status
curl "http://localhost:8000/api/status/abc123"

# Download result
curl "http://localhost:8000/api/download/abc123" -o result.zip
```

---

## 🧪 Testing

### Run All Tests

```bash
poetry run pytest
```

### Run Specific Tests

```bash
# Unit tests only
poetry run pytest backend/tests/unit/

# Integration tests only
poetry run pytest backend/tests/integration/

# Test specific file
poetry run pytest backend/tests/unit/test_parser.py

# Test with coverage
poetry run pytest --cov=app --cov-report=html
open htmlcov/index.html  # View coverage report
```

### Test with Sample Files

```bash
# Convert sample file
poetry run python -m app.pipeline.converter samples/xmlv1-sample.xml

# Output will be in outputs/ directory
```

---

## 🚨 Critical Rules

**NEVER** do these:
1. ❌ Generate MathML markup (use `<image>` for equations)
2. ❌ Modify image files (only copy them)
3. ❌ Change text casing unless required by schema
4. ❌ Use P1/P2 in IDs (use V1.0/V2.0 instead)

**ALWAYS** do these:
1. ✅ Transform IDs: `IBC2024P1_Ch08` → `IBC2024V1.0_Vo1_Ch08`
2. ✅ Update `rid` attributes (they don't auto-refresh)
3. ✅ Validate with XSD + Schematron before delivery
4. ✅ Preserve exact source content

See [.aicontext](.aicontext) for complete rules.

---

## 💰 Cost Estimation

**Claude Sonnet 4 Pricing**:
- Input: $3 per million tokens
- Output: $15 per million tokens

**Typical Conversion**:
- ~50K input tokens + ~10K output tokens
- **Cost: ~$0.30 per file**
- **Target: < $0.50 per file total**

---

## 🐛 Troubleshooting

### Poetry Not Found

```bash
export PATH="$HOME/.local/bin:$PATH"
source ~/.bashrc  # or ~/.zshrc
poetry --version
```

### Python Version Mismatch

```bash
# Ubuntu/Debian
sudo apt update
sudo apt install python3.11 python3.11-venv

# macOS
brew install python@3.11

# Tell Poetry to use Python 3.11
poetry env use python3.11
```

### API Key Not Working

1. Check `.env` file exists (copy from `.env.example`)
2. Verify `OPENAI_API_KEY` and `OPENAI_BASE_URL` are set correctly
3. Test proxy connectivity: ping your company proxy URL
4. Ensure the model name is correct: `claude-4-sonnet-20250514`

### Validation Failing

1. Ensure schema files exist in `schemas/` directory
2. Check XSD version is v1.29.04
3. Check Schematron version is BC01.00.07
4. Run validation stages separately to isolate issue

### Frontend Blank Screen

**Symptom**: Browser shows blank screen at http://localhost:5174

**Common Causes**:

1. **TypeScript Import Error** (Most Common)
   - Check browser console (F12) for errors
   - If you see "does not provide an export named 'AxiosInstance'":
     - This is a type-only import error
     - Ensure `api.ts` uses: `import axios, { type AxiosInstance } from 'axios';`
   
2. **Stale Cache**
   - Hard refresh: `Ctrl+Shift+R` (Windows/Linux) or `Cmd+Shift+R` (Mac)
   - Clear Vite cache:
     ```bash
     cd frontend
     rm -rf node_modules/.vite
     npm run dev
     ```

3. **Module Not Found**
   - Reinstall dependencies:
     ```bash
     cd frontend
     rm -rf node_modules
     npm install
     npm run dev
     ```

4. **Port Conflict**
   - Check if port 5173/5174 is already in use
   - Vite will automatically try the next available port

**Debug Steps**:
```bash
# 1. Check for TypeScript errors
cd frontend
npx tsc --noEmit

# 2. Check Vite console output for errors
npm run dev

# 3. Open browser console (F12) and check for JavaScript errors
```

### Backend Not Responding

**Symptom**: Frontend can't connect to backend

**Solutions**:

1. **Check Backend is Running**
   ```bash
   curl http://localhost:8000/api/health
   # Should return: {"status":"healthy",...}
   ```

2. **CORS Issues**
   - Ensure `.env` has correct CORS origins
   - Backend should allow `http://localhost:5173,http://localhost:5174`

3. **Check API URL**
   - Frontend `.env` should have: `VITE_API_URL=http://localhost:8000`
   - Restart frontend after changing .env

---

## 📚 Documentation

### Quick Reference (Root Level)
- [.aicontext](.aicontext) - Quick reference for AI agents
- [README.md](README.md) - This file (project overview)
- [guides/DEVELOPMENT.md](guides/DEVELOPMENT.md) - Project status & roadmap
- [PROGRESS.md](PROGRESS.md) - Session-by-session changelog

### Detailed Documentation (docs/)
- [Project_Overview_Architecture.md](docs/Project_Overview_Architecture.md) - Complete architecture
- [ICC_XML2_Agent_Standard.md](docs/ICC_XML2_Agent_Standard.md) - XML 2.0 conversion rules
- [ICC_XML2_Tech_Stack.md](docs/ICC_XML2_Tech_Stack.md) - Technology specifications
- [ICC_XML_V1_to_V2_Conversion.md](docs/ICC_XML_V1_to_V2_Conversion.md) - Conversion guidelines

---

## 🤝 Contributing

### For Human Developers

1. Read [guides/DEVELOPMENT.md](guides/DEVELOPMENT.md) for project roadmap
2. Check [PROGRESS.md](PROGRESS.md) for recent changes
3. Create feature branch: `git checkout -b feature/your-feature`
4. Write tests first (TDD)
5. Run tests and linters before committing
6. Update documentation

### For AI Agents

1. **Start of session**: Read [.aicontext](.aicontext) and [PROGRESS.md](PROGRESS.md)
2. **During work**: Update progress in session memory
3. **End of session**: 
   - Add entry to [PROGRESS.md](PROGRESS.md)
   - Update [PROGRESS.md](PROGRESS.md) with completed tasks
   - Note next steps clearly

---

## 📄 License

*To be determined by ICC*

---

## 📞 Support

**For AI Agents**: Read [.aicontext](.aicontext) for troubleshooting.

**For Humans**: Contact ICC XML Conversion Team.

---

**Created**: 13 May 2026  
**Last Updated**: 19 May 2026 (Session 26)  
**Status**: Production-ready — 215 tests passing
