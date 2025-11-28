# DCMAIDBot Testing Suite

This document describes the complete testing strategy for DCMAIDBot, following PRP-010 requirements with exactly 3 core E2E tests and focused unit tests aligned with PRPs.

## 🎯 Testing Philosophy (PRP-010 Implementation)

**Streamlined to 7 E2E Tests:**
1. **Comprehensive Conversation Journey** - Single long conversation covering all features (memory, VAD, mood, tools, lessons) with LLM Judge evaluation
2. **Status Check** - Single status call with thoughts polling (version, self-check, crypto) and LLM Judge analysis
3. **Platform Integration** - Manual TG/Discord integration testing with admin confirmation (pre/post-release)
4. **Friends System** - Friendship management and social features testing
5. **Static World Viewer** - Complete static world visualization testing
6. **Mood System** - Emotional analysis and mood tracking validation
7. **RPG System** - Role-playing game mechanics integration testing

**Behavioral Unit Tests:**
- Focus on PRP requirements and DoD validation
- Test user-visible behavior, not implementation details
- Aligned with business outcomes
- DDD terms (expectations vs implementation testing)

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

### `test_integrations.py` (Core Integration Tests)
- PRP-008: tests multi-chat processing capabilities
- PRP-008: validates cross-platform message routing
- PRP-008: verifies unified memory access across platforms
- PRP-008: tests command parity between platforms
- PRP-008: runs LLM Judge evaluation on integration results

### `test_friends_functionality.py` (REMOVED - merged into conversation journey)
- PRP-019: friendship management testing
- PRP-019: friend request handling
- PRP-019: social features validation

### `test_cross_platform_integration.py` (REMOVED - integrated into test_integrations.py)
- PRP-008: cross-platform memory access
- PRP-008: unified command handling
- PRP-008: platform-specific behavior validation

### `test_mood_system_integration.py` (Mood System Specialization)
- PRP-005: emotional analysis validation
- PRP-005: mood tracking functionality
- PRP-005: VAD scoring system testing

### `test_rpg_system_integration.py` (RPG System Specialization)
- PRP-008: role-playing game mechanics
- PRP-008: game session management
- PRP-008: character progression testing

### `test_tools_system_integration.py` (Tools System Specialization)
- PRP-009: external tool integration
- PRP-009: tool execution validation
- PRP-009: tool error handling

### `test_prp016_static_world_integration.py` (Static World Specialization)
- PRP-016: static world viewer functionality
- PRP-016: HTML asset validation
- PRP-016: PNG image verification
- PRP-016: visual analysis with LLM Judge

### `test_platform_integration.py` (Manual Testing - PRP-010)
- PRP-010: Telegram webhook endpoint testing
- PRP-010: Discord webhook endpoint testing
- PRP-010: cross-platform message routing validation
- PRP-010: webhook security testing
- **Execution**: Manual pre-release and post-release with admin confirmation

### `test_call_handler.py` (Unit Tests)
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
# Full E2E test suite (includes Journey & Status)
./run.sh test-e2e --verbose

# Platform Integration Testing (Manual - PRP-010 requirement)
./run.sh test-platform-integration --verbose
# Requires admin confirmation before proceeding
```

### Post-Release Tests (Validation)
```bash
# Production health check
curl -f https://your-bot-url/health

# E2E validation against production
BASE_URL=https://your-bot-url ./run.sh prod-test

# Platform Integration Validation (Mandatory - PRP-010)
./run.sh test-platform-integration --prod --verbose
# Requires admin confirmation of production deployment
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

# Platform Integration (PRP-010)
DISCORD_BOT_TOKEN=your_discord_bot_token  # Required for Discord integration tests
DISCORD_APPLICATION_ID=your_discord_application_id
DISCORD_PUBLIC_KEY=your_discord_public_key
MASTER_API_KEY=your_master_api_key  # Required for /call endpoint testing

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

## 🤖 LLM Judge Evaluation (Updated Implementation)

The LLM Judge evaluates E2E test results using GPT-4 when `OPENAI_API_KEY` is set. This provides expert validation of test quality and business value.

### Core Tests (Updated PRP-010 Strategy)

Following the streamlined approach with exactly 3 core E2E tests:

1. **test_conversation_journey.py** - Single comprehensive conversation test
   - Covers: Memory storage, VAD analysis, tool usage, multi-chat processing
   - Uses 200+ realistic messages from conversation1.txt and conversation2.txt
   - Tests memory isolation with different user_id values
   - Validates emotional analysis and mood tracking

2. **test_status_check.py** - Status endpoint validation
   - Validates all required fields present
   - Checks version_thoughts, self_check_thoughts, crypto_thoughts
   - Verifies total_summary and chat_summaries fields
   - Tests self_check_time_sec measurement

3. **test_integrations.py** - Platform integration testing
   - Tests webhook connectivity
   - Validates event storage system
   - Checks robo-friendship handshake
   - Tests MCP tools integration
   - Validates authentication across platforms

### Evaluation Process

1. **Run Tests**:
   ```bash
   # Run with LLM judge evaluation
   python tests/run_e2e_with_judge.py
   ```

2. **LLM Judge Analyzes**:
   - Test source code for synthetic checks
   - Test results for real behavior validation
   - Business value alignment with PRP requirements
   - Risk assessment for fake/synthetic results

3. **Scoring Metrics**:
   - **Confidence** (0-100): Judge's confidence in evaluation
   - **Acceptance** (0-100): Does test meet requirements
   - **Risk** (0-100): Risk of synthetic/false results
   - **Verdict**: PASS/FAIL with detailed reasoning

4. **Success Criteria**:
   - Average acceptance score >= 80
   - Average risk score <= 50
   - Average confidence score >= 70

### Test Data

#### Large-Scale Conversations
- `tests/data/conversation1.txt`: 200+ messages for Alex (user_id: 12345)
- `tests/data/conversation2.txt`: 200+ messages for Maria (user_id: 67890)
- `tests/data/expectations.txt`: Validation questions for LLM judge

#### Results Storage
All results saved to `test_results/`:
- `alex_conversation.json`: Alex's full conversation data
- `maria_conversation.json`: Maria's full conversation data
- `status_check_data.json`: Status endpoint validation
- `integration_test_data.json`: Integration test summary
- `e2e_summary_report.json`: Overall LLM judge evaluation

### Running Without LLM Judge

Tests can run without OpenAI API key, but judge evaluation will be skipped:
```bash
# Tests run but no LLM evaluation
OPENAI_API_KEY= ./run.sh test-e2e
```

### CI/CD Integration

#### Pre-Release
```bash
# Run against dev environment
BASE_URL=https://dev.dcmaidbot.com python tests/run_e2e_with_judge.py

# Check acceptance > 80 and risk < 50
```

#### Post-Release
```bash
# Run against production
BASE_URL=https://dcmaidbot.theedgestory.org python tests/run_e2e_with_judge.py

# Verify no regressions in results
```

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
