# DCMAIDBot E2E Tests

## Overview

This directory contains three comprehensive End-to-End (E2E) tests that validate DCMAIDBot's real functionality. These tests use an LLM-Judge system to ensure tests are authentic and not synthetic, providing confidence in the implementation.

## Test Structure

### Three Core E2E Tests

1. **`test_status_check.py`** - Status Endpoint Validation
   - Tests `/status` endpoint with all expected fields
   - Validates version matches `pyproject.toml`
   - Checks `version_thoughts` and `self_check_thoughts` are generated
   - Verifies crypto thoughts with market data
   - Ensures token tracking is working
   - Validates all service statuses

2. **`test_conversation_journey.py`** - Complete Conversation Pipeline
   - Single long conversation testing all available features
   - Tests real commands: `/start`, `/help`, `/status`, `/search`, `/joke`, `/mcp`, `/api`, `/lesson`, `/friends`, `/remind`, `/rumors`, `/mood`, `/event`
   - Validates memory extraction and search functionality
   - Tests MCP tools integration
   - Checks API key management
   - Verifies admin and friend-only features

3. **test_external_integrations.py` - External System Integrations
   - Tests Telegram and Discord webhook handling
   - Validates Domik tool functionality
   - Tests robo-friendship system via `/call` commands
   - Validates event storage and retrieval
   - Tests account linking (`/link`, `/unlink`)
   - Tests nudge system functionality

### LLM Judge System

**File**: `tests/utils/llm_judge.py`

The LLM Judge provides intelligent validation of test results:
- **Confidence Score** (0-100): How confident the judge is in the evaluation
- **Acceptance Score** (0-100): Whether test meets acceptance criteria
- **Risk Score** (0-100): Risk of synthetic/fake tests vs real functionality testing
- **Detailed Analysis**: Issues, recommendations, and violations

## Running Tests

### Prerequisites

1. **Set Required Environment Variables**:
   ```bash
   export OPENAI_API_KEY="your-openai-api-key"
   export ADMIN_IDS="123456789"
   export MASTER_API_KEY="test-master-key"
   ```

2. **Install Dependencies**:
   ```bash
   pip install -r requirements.txt
   pip install pytest aiohttp openai
   ```

### Test Execution

#### Run All E2E Tests
```bash
cd tests/e2e
python -m pytest -v
```

#### Run Individual Tests
```bash
# Status endpoint test
python -m pytest test_status_check.py -v -s

# Conversation journey test
python -m pytest test_conversation_journey.py -v -s

# External integrations test
python -m pytest test_external_integrations.py -v -s
```

### Test Result Files

Results are saved to `test_results/` directory:
- `{test_name}_result.json` - Complete test results with LLM judge analysis
- `{test_name}_comparison.json` - Comparison with previous test run (if available)

## Test Categories

### Pre-Release (Mandatory)
- Run all E2E tests before release
- Ensure minimum acceptance score of 50%
- Verify risk score is below 50%

### Development (Local)
- Run individual tests during development
- Use saved result files for comparison
- Focus on specific feature testing

### Post-Release (Manual)
- Run tests against production environment
- Validate with real Telegram/Discord bots
- Use admin commands to verify status

## Configuration

### Environment Variables

| Variable | Required | Description |
|----------|----------|-------------|
| `OPENAI_API_KEY` | **YES** | OpenAI API key for LLM Judge |
| `ADMIN_IDS` | YES | Comma-separated admin Telegram IDs |
| `MASTER_API_KEY` | YES | Master authentication key |
| `DATABASE_URL` | Optional | Database connection string |
| `TELEGRAM_BOT_TOKEN` | Optional | Telegram bot token for webhook tests |
| `DISCORD_BOT_TOKEN` | Optional | Discord bot token for webhook tests |

### LLM Judge Settings

| Variable | Default | Description |
|----------|---------|-------------|
| `LLM_JUDGE_MODEL` | `gpt-4o-mini` | OpenAI model for evaluation |
| `MAX_CONTEXT_LENGTH` | 100000 | Maximum tokens for LLM analysis |

## Test Data Flow

```
Test Request
    ↓
Execute Commands / HTTP Requests
    ↓
Collect Responses and History
    ↓
Pass to LLM Judge with:
    - Test Source Code
    - All Payloads/Responses
    - Expected Features
    ↓
LLM Judge Analysis
    - Confidence Score
    - Acceptance Score
    - Risk Assessment
    - Detailed Recommendations
    ↓
Save Result to File
    ↓
Pass/Fail Determination
```

## Validation Criteria

### Confidence Score
- **80-100**: Very confident in evaluation
- **60-79**: Confident with minor uncertainties
- **40-59**: Some confidence, missing context
- **20-39**: Low confidence, high uncertainty
- **0-19**: Not confident, evaluation unreliable

### Acceptance Score
- **80-100**: Test fully meets criteria, ready for production
- **60-79**: Test mostly meets criteria, minor improvements needed
- **40-59**: Test partially meets criteria, significant improvements needed
- **20-39**: Test minimally meets criteria, major rewrite needed
- **0-19**: Test fails criteria, complete rewrite needed

### Risk Score
- **0-20**: Low risk, tests real functionality
- **21-40**: Low-medium risk, mostly real testing
- **41-60**: Medium risk, some synthetic elements
- **61-80**: High risk, many synthetic tests
- **81-100**: Very high risk, mostly or entirely synthetic

## Troubleshooting

### Test Fails at Start
1. Check OPENAI_API_KEY is set correctly
2. Verify server can start: `python3 -m src.api.bot`
3. Check authentication headers are correct

### LLM Judge Errors
1. Verify OpenAI API quota and billing
2. Check model availability (`gpt-4o-mini`)
3. Reduce context length if token limit exceeded

### Webhook Tests Fail
1. Check webhook endpoints are registered
2. Verify payload format is correct
3. Check authentication if required

### Integration Tests Fail
1. Verify all services are running
2. Check environment configuration
3. Test individual components in isolation

## Best Practices

### Test Writing
1. Test real functionality, not implementation details
2. Use actual commands and HTTP requests
3. Include both positive and negative test cases
4. Maintain conversation context where appropriate
5. Focus on user-visible behavior

### LLM Judge Usage
1. Provide clear evaluation criteria
2. Include context from specifications
3. Use specific, measurable expectations
4. Balance between automation and manual review
5. Track trends over multiple test runs

### CI/CD Integration
1. Run tests automatically on pull requests
2. Fail builds if acceptance score < 50%
3. Store results for trend analysis
4. Use risk scores to prioritize fixes
5. Implement manual review gates for critical failures
