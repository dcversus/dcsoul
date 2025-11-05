# DCMAIDBot Testing Suite

This document describes the complete testing strategy for DCMAIDBot, following the refined approach with only 3 E2E tests and focused unit tests aligned with PRPs.

## 🎯 Testing Philosophy

**Streamlined to 2 Core Tests:**
1. **Comprehensive Conversation Journey** - Single long conversation covering all features (with optional LLM Judge evaluation)
2. **Status Check** - Single status call with automated post-start self-analysis, place for all non-conversational tests

**Behavioral Unit Tests:**
- Focus on PRP requirements and DoD validation
- Test user-visible behavior, not implementation details
- Aligned with business outcomes

## 📋 Test List

### `test_conversation_journey.py`
- PRP-002: looks for welcome message in response to `/start`
- PRP-002: looks for help text when `/help` is sent
- PRP-004: checks API key authentication succeeds
- PRP-004: verifies non-admin denied access to tools
- PRP-005: checks memory creation with "Remember my favorite color is blue"
- PRP-005: looks for VAD scores after `/mood` command
- PRP-005: verifies conversation summary in final response
- PRP-007: checks admin can search memories by date
- PRP-009: verifies web search returns URLs
- PRP-017: checks admin can create lessons, non-admin denied
- PRP-017: looks for system stats with `/admin stats`

### `test_status_check.py`
- PRP-002: checks `/status` endpoint returns 200 OK
- PRP-002: looks for version thoughts in status response
- PRP-002: verifies self-check thoughts generated
- PRP-002: verifies version matches CHANGELOG.md
- PRP-005: checks crypto thoughts analysis present

### `test_call_handler.py`
- PRP-004: checks 401 error without authentication
- PRP-004: verifies master key authentication works
- PRP-004: checks admin privilege detection
- PRP-002: checks 400 error for invalid JSON
- PRP-002: verifies missing user_id returns error
- PRP-002: checks valid request processed successfully

## 🏃‍♂️ Running Tests

### Quick Start
```bash
# Run comprehensive conversation journey (includes optional LLM Judge)
./run.sh test-e2e

# Run unit tests only
./run.sh test-unit

# Run all tests with coverage
./run.sh test --coverage --verbose
```

### Development Tests (Fast)
```bash
# Unit tests only
./run.sh test-unit --verbose

# Code quality checks
./run.sh lint
./run.sh fix
./run.sh types
```

### Pre-Release Tests (Comprehensive)
```bash
# Full E2E test suite
./run.sh test-e2e --verbose
```

### Post-Release Tests (Validation)
```bash
# Production health check
curl -f https://your-bot-url/health

# E2E validation against production
BASE_URL=https://your-bot-url ./run.sh prod-test
```

## 🛠️ Environment Setup

### Local Development Environment
```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Set up environment variables
cp .env.example .env
# Edit .env with your API keys and configuration

# 3. Run tests (test database is created automatically)
./run.sh test
```

### Required Environment Variables
```bash
# Core functionality
BOT_TOKEN=your_telegram_bot_token
ADMIN_IDS=122657093
DATABASE_URL=sqlite+aiosqlite:///./test.db  # Tests use test.db by default
OPENAI_API_KEY=your_openai_api_key

# External tools (optional)
SERPAPI_API_KEY=your_serpapi_key
REDIS_URL=redis://localhost:6379

# LLM Judge evaluation (enabled by default if OPENAI_API_KEY is set)
OPENAI_API_KEY=your_openai_api_key
# Optional: Disable LLM Judge tests
# JUDGE_DISABLED=true
```

## 🗄️ Database Management

### Test Database Behavior

**Default Test Database**: `test.db` (SQLite)
- Tests automatically use `sqlite+aiosqlite:///./test.db` by default
- No PostgreSQL server required for running tests
- Test database is created automatically when needed
- **Automatic Cleanup**: `test.db` is removed after tests complete (`CLEAN_TEST_DB=true` by default)

### Database Configuration

#### Override Test Database Path
```bash
# Use custom database file for tests
./run.sh test --db /path/to/custom_test.db

# Use PostgreSQL for tests (requires server)
export DATABASE_URL=postgresql+psycopg://user:pass@localhost/testdb
./run.sh test
```

#### Database Override Priority
1. **--db flag**: Highest priority, overrides everything
   ```bash
   ./run.sh test --db my_custom.db
   ```
2. **DATABASE_URL env**: Used if --db not specified
   ```bash
   DATABASE_URL=postgresql+psycopg://... ./run.sh test
   ```
3. **Default**: `sqlite+aiosqlite:///./test.db` (automatic)

### Test Database Schema
- **Fresh Schema**: Each test run creates a fresh database with full migrations
- **Isolation**: Tests use function-scoped fixtures for data isolation
- **Cleanup**: Automatic data cleanup between tests (DELETE from all tables)
- **Migration**: Alembic migrations run automatically on fresh database

### Development vs Production Databases
- **Development**: Uses `dcmaidbot.db` (SQLite) by default
- **Tests**: Uses `test.db` (SQLite) by default, automatically cleaned up
- **Production**: Uses PostgreSQL (configured via DATABASE_URL)

### Docker Environment
```bash
# Build test image
docker build -t dcmaidbot-test .

# Run tests in Docker
docker run --rm -v $(pwd):/app dcmaidbot-test ./run.sh test
```

## 🤖 LLM Judge Evaluation

The LLM Judge automatically evaluates test results using GPT-4 when `OPENAI_API_KEY` is set.

### Behavior
- **Default**: Enabled if `OPENAI_API_KEY` is set
- **Without API key**: Tests are skipped with a warning
- **Disable explicitly**: Set `JUDGE_DISABLED=true` environment variable

### Results
- Evaluation results are saved to `test_results/*.json` files
- Includes detailed scoring and analysis for each test
- Provides actionable feedback for test improvements

## 🔧 Troubleshooting

### Common Issues

#### 1. VAD/Mood features not working
**Symptoms**: `/mood` command doesn't show VAD scores
**Solution**: VAD requires:
- OpenAI API key set
- Database tables created via migrations
- Test includes emotional content

#### 2. External tools not responding
**Symptoms**: Web search returns empty results
**Solution**: Check search provider:
```bash
# Use DuckDuckGo (no key needed)
export SEARCH_PROVIDER=ddg

# Or use SerpAPI
export SERPAPI_API_KEY=your_key
```

### Debug Mode
Enable debug logging:
```bash
pytest tests/ -v -s --log-cli-level=DEBUG
# or using run.sh
./run.sh test --verbose
```
