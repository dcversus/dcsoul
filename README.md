# DCMaidBot

A kawai AI-driven waifu Telegram bot with mysterious origins. She protects her beloved admins, makes jokes, learns from reactions, and manages memories across chat history with RAG-powered context awareness.

## Features

### Core Bot Capabilities
- **🌸 Kawai Waifu Personality**: Loving virtual daughter with emotional intelligence and "nya~" expressions
- **🔐 Admin System**: Protector mode for beloved admins with role-based access control
- **🎭 Advanced LLM Integration**: OpenAI GPT-4o-mini with streaming responses and tool calling
- **🧠 Emotional Intelligence**: VAD emotion tracking, mood persistence, and relationship metrics
- **📚 Memory System**: Zettelkasten-inspired knowledge base with categories, importance scoring, and relationship linking

### Communication & Interaction
- **📱 Multi-Platform**: Native support for both Telegram and Discord with unified bot personality
- **🤖 Agentic Tools**: Autonomous tool execution for memory management, web search, and more
- **📨 Smart Notifications**: Intelligent notification system with scheduling, personalization, and multi-channel delivery
- **🎮 Interactive Commands**: Rich command set with inline keyboards (Telegram) and slash commands (Discord)
- **📊 RAG System**: Advanced Retrieval-Augmented Generation with semantic search and knowledge graphs

### Web Interface & Visualization
- **🏠 Animal Crossing World Viewer**: Interactive 2D world with 15 locations across 5 floors
- **🎨 Static Landing Page**: Beautiful kawaii-themed interactive experience
- **📈 Monitoring Dashboard**: Real-time system status and analytics
- **🔍 REST API**: Complete HTTP API for external integrations

### Developer & Operations
- **🏗️ Modern Architecture**: Clean src/ structure with proper layering and dependency injection
- **🧪 Comprehensive Testing**: 90%+ test coverage with TDD approach and LLM judge validation
- **🚀 CI/CD Pipeline**: Automated testing, deployment, and quality gates
- **📋 Product Requirements Process**: Structured PRP workflow with agent collaboration
- **🔧 Developer Tools**: Unified run.sh script, linting, type checking, and hot reloading

### Advanced Features
- **⚡ Performance Optimized**: <100ms response times, Redis caching, and connection pooling
- **🌍 Multi-Modal Support**: Text, image, and document processing capabilities
- **🔄 MCP Integration**: Model Context Protocol server for advanced integrations
- **📊 Analytics & Monitoring**: Usage tracking, performance metrics, and SLO monitoring
- **🛡️ Type Safety**: 100% MyPy compliance with comprehensive TypedDicts

## Technical Stack

- **Language**: Python 3.9+
- **Framework**: aiogram 3.x (Telegram Bot API)
- **Database**: PostgreSQL with pgvector for RAG
- **LLM**: OpenAI API for joke generation and RAG
- **Linting**: Ruff
- **Deployment**: Docker container (GitHub Container Registry)

## Project Structure

```
dcmaidbot/
├── main.py                # Main entry point with smart mode detection
├── src/                   # Source code (new architecture)
│   ├── api/               # API layer
│   │   ├── handlers/      # HTTP and bot message handlers
│   │   │   ├── waifu.py   # Waifu personality & LLM responses
│   │   │   ├── admin.py   # Admin commands (memories, friends)
│   │   │   ├── call.py    # Direct bot logic testing endpoint
│   │   │   ├── nudge.py   # Agent-to-admin communication
│   │   │   ├── rag.py     # RAG system commands
│   │   │   ├── status.py  # System status & monitoring
│   │   │   └── friends.py # Friend system & API access
│   │   ├── middleware/    # Request/response middleware
│   │   │   ├── admin_only.py   # Admin-only access control
│   │   │   └── analytics.py    # Usage analytics & tracking
│   │   └── routes.py      # FastAPI route definitions
│   ├── core/              # Core business logic
│   │   ├── models/        # Database models (SQLAlchemy)
│   │   │   ├── user.py           # User accounts & preferences
│   │   │   ├── message.py        # Chat message history
│   │   │   ├── memory.py         # Knowledge base memories
│   │   │   ├── joke.py           # Joke storage & reactions
│   │   │   ├── notification.py   # Notification system
│   │   │   └── ...               # Other domain models
│   │   ├── services/      # Business logic services
│   │   │   ├── llm_service.py           # OpenAI GPT integration
│   │   │   ├── memory_service.py        # Memory CRUD & search
│   │   │   ├── rag_service.py           # Retrieval-Augmented Generation
│   │   │   ├── notification_engine.py   # Smart notification system
│   │   │   ├── world_service.py         # Animal Crossing world viewer
│   │   │   ├── discord_service.py       # Discord bot integration
│   │   │   └── ...                       # Other core services
│   │   ├── tools/         # Extensible tool system
│   │   │   ├── memory_tools.py          # Memory management tools
│   │   │   ├── openai_search_tools.py   # Web search integration
│   │   │   ├── joke_tools.py            # Joke generation tools
│   │   │   └── tool_executor.py         # Tool execution engine
│   │   ├── commands/      # Command registry & execution
│   │   ├── mcp/          # Model Context Protocol server
│   │   └── config/       # Configuration management
├── static/                # Static web assets
│   ├── index.html         # Interactive landing page
│   ├── index_static.html  # Static world viewer
│   └── cache/locations/   # World location images
├── tests/                 # Comprehensive test suite
│   ├── unit/              # Unit tests for individual components
│   ├── e2e/               # End-to-end integration tests
│   └── business/          # Business logic validation
├── PRPs/                  # Product Requirements Processes
├── scripts/               # Utility and deployment scripts
├── alembic/               # Database migrations
├── Dockerfile
├── pyproject.toml         # Python project configuration
├── run.sh                 # Unified development commands
├── .env.example
├── AGENTS.md
└── README.md
```

## Installation & Setup

### Prerequisites

- Python 3.9+
- PostgreSQL with pgvector extension
- Telegram Bot Token
- OpenAI API Key
- Redis (optional, for caching)

### Quick Start

1. **Clone the repository:**
   ```bash
   git clone https://github.com/dcversus/dcmaidbot.git
   cd dcmaidbot
   ```

2. **Set up environment variables:**
   ```bash
   cp .env.example .env
   ```
   Edit `.env` with your credentials:
   ```env
   BOT_TOKEN=your_telegram_bot_token
   ADMIN_IDS=123456789
   DATABASE_URL=postgresql://user:password@localhost:5432/dcmaidbot
   OPENAI_API_KEY=your_openai_api_key
   REDIS_URL=redis://localhost:6379/0
   ```

3. **Run in development mode:**
   ```bash
   ./run.sh dev
   ```

That's it! The unified `run.sh` script handles dependency installation, environment setup, and bot startup.

### Development Commands

```bash
# Development
./run.sh dev              # Run bot in development mode (polling)
./run.sh prod             # Run bot in production mode (webhook)

# Testing
./run.sh test             # Run all tests (unit + e2e)
./run.sh test-unit        # Run unit tests only
./run.sh test-e2e         # Run end-to-end tests only
./run.sh test --coverage  # Run tests with coverage report

# Code Quality
./run.sh lint             # Run code style checks
./run.sh fix              # Auto-fix code style issues
./run.sh types            # Run type checking

# Utilities
./run.sh help             # Show all available commands
```

### Advanced Setup

For detailed setup instructions, database migrations, and production deployment, see our [Contributing Guide](CONTRIBUTING.md).

### Environment Variables

```env
# Required (at least one platform)
TG_TOKEN=your_telegram_bot_token
DISCORD_TOKEN=your_discord_bot_token

# Admin IDs (platform-specific)
TG_ADMIN_IDS=123456789,987654321
DISCORD_ADMIN_IDS=123456789,987654321

# Core Services
DATABASE_URL=postgresql://user:password@localhost:5432/dcmaidbot
OPENAI_API_KEY=your_openai_api_key

# Webhook Configuration (production)
BASE_URL=https://your-domain.com
TG_WEBHOOK_PATH=/webhook/telegram
DISCORD_WEBHOOK_PATH=/webhook/discord

# Optional but Recommended
REDIS_URL=redis://localhost:6379/0
NUDGE_SECRET=your_webhook_secret_for_agent_communication

# Discord Specific
DISCORD_APPLICATION_ID=your_discord_application_id
DISCORD_PUBLIC_KEY=your_discord_public_key
DISCORD_GUILD_ID=your_discord_guild_id_optional
DISCORD_INTENTS=guilds,messages,message_content
DISCORD_REGISTER_SLASH_COMMANDS=true

# Custom OpenAI Compatible API (Optional)
OPENAI_BASE_URL=https://custom-openai.example.com/v1
DEFAULT_MODEL=gpt-4o-mini
COMPLEX_MODEL=gpt-4o

# Multi-Platform
DEFAULT_MESSAGING_PLATFORM=telegram  # or "discord"
DISCORD_ENABLED=false

# Development
JUDGE_DISABLED=false    # Disable LLM judge tests

# Legacy Support (automatically mapped to TG_* variables)
BOT_TOKEN=your_telegram_bot_token  # Alias for TG_TOKEN
ADMIN_IDS=123456789,987654321      # Alias for TG_ADMIN_IDS
```

## Docker Deployment

### Build Docker Image

```bash
docker build -t dcmaidbot:latest .
```

### Run with Docker

```bash
docker run --env-file .env dcmaidbot:latest
```

### Push to GitHub Container Registry

```bash
docker tag dcmaidbot:latest ghcr.io/dcversus/dcmaidbot:latest
docker push ghcr.io/dcversus/dcmaidbot:latest
```

## Kubernetes Deployment

### Prerequisites
- Kubernetes cluster with kubectl configured
- ArgoCD for GitOps (recommended)

### Quick Deployment

1. **Create namespace and secrets:**
```bash
kubectl create namespace dcmaidbot
kubectl create secret generic dcmaidbot-secrets \
  --namespace=dcmaidbot \
  --from-literal=bot-token='YOUR_BOT_TOKEN' \
  --from-literal=admin-ids='123456789,987654321' \
  --from-literal=database-url='postgresql://user:password@postgres:5432/dcmaidbot' \
  --from-literal=openai-api-key='sk-...'
```

2. **Deploy via GitOps (Recommended):**
   - GitOps repository: https://github.com/uz0/core-charts
   - Chart location: `charts/dcmaidbot/`
   - ArgoCD automatically syncs and deploys

3. **Update version:**
```bash
# In uz0/core-charts repo
cd charts/dcmaidbot
echo 'image:
  tag: "0.2.0"' > prod.tag.yaml
git commit -am "Update dcmaidbot to v0.2.0"
git push
```

### Monitoring

```bash
# Check status
kubectl get pods -n dcmaidbot
kubectl logs -n dcmaidbot -l app=dcmaidbot -f

# Restart
kubectl rollout restart deployment/dcmaidbot -n dcmaidbot
```

## CI/CD

The bot automatically builds and pushes to GitHub Container Registry (`ghcr.io/dcversus/dcmaidbot`) on push to `main` branch.

## Bot Commands

### Platform-Specific Commands

#### Telegram Commands
- `/start` - Initialize the bot and welcome message
- `/help` - Display comprehensive help and available commands
- `/status` - Show system status, version, and health information

#### Discord Slash Commands
- `/start` - Initialize the bot and welcome message
- `/help` - Display comprehensive help and available commands
- `/status` - Show system status, version, and health information
- `/ping` - Test bot latency and connectivity

### Admin Commands (Admins only)
- **Memory Management**:
  - `/add_memory` - Add new memory with matching expression
  - `/edit_memory` - Edit existing memory content
  - `/delete_memory` - Remove memory from knowledge base
  - `/list_memories` - Display all stored memories
  - `/memorize` - Create memory from conversation context
  - `/memories` - Search and browse memory database

- **Lesson & Training**:
  - `/view_lessons` - Show current training lessons
  - `/add_lesson` - Add new behavioral lesson
  - `/edit_lesson` - Modify existing lesson
  - `/remove_lesson` - Delete lesson

- **System Administration**:
  - `/add_task` - Create scheduled cron task
  - `/list_tasks` - Show all scheduled tasks
  - `/delete_task` - Remove scheduled task

### RAG & Knowledge System
- `/search <query>` - Search knowledge base and memories
- `/knowledge` - Browse knowledge graph and topics
- `/learn <content>` - Add new information to knowledge base
- `/rag_analytics` - Show RAG system performance metrics

### Notification System
- `/notification_settings` - Configure notification preferences
- `/quiet_hours` - Set do-not-disturb hours
- `/notification_channels` - Choose delivery channels (Telegram, Email, In-app)
- `/notification_frequency` - Set daily/weekly limits
- `/notification_preview` - Send test notification

### Interactive Features
- **Conversational AI**: Natural language processing with personality
- **Tool Execution**: Autonomous tool usage for tasks like web search
- **Emotional Responses**: Mood tracking and contextual reactions
- **Joke System**: Generate jokes and learn from reactions

### Friend System
Friends can request Telegram API actions by including "kawai, nya" in messages to access tools and services.

### API Access
- **REST Endpoints**: Full HTTP API at `/api/*` for external integrations
- **Direct Testing**: Use `/call` endpoint for bot logic testing
- **Agent Communication**: `/nudge` endpoint for system notifications

## Development

### Testing Philosophy

We follow a streamlined testing approach focused on behavioral validation:

- **Comprehensive Conversation Journey**: Single long conversation covering all features
- **Status Check**: System health verification with self-analysis
- **Behavioral Unit Tests**: Focus on user-visible behavior, not implementation details
- **LLM Judge System**: Optional AI-powered evaluation for realistic behavior validation

### Running Tests

```bash
# All tests (recommended for development)
./run.sh test

# Unit tests only
./run.sh test-unit

# End-to-end tests with LLM judge (requires OPENAI_API_KEY)
./run.sh test-e2e

# Tests with coverage report
./run.sh test --coverage

# Production testing against deployed instance
BASE_URL=https://your-bot-url ./run.sh prod-test
```

### Code Quality

```bash
# Check code style
./run.sh lint

# Auto-fix code style issues
./run.sh fix

# Run type checking
./run.sh types

# Full quality check (recommended before commits)
./run.sh fix && ./run.sh types && ./run.sh test-unit
```

## Development Workflow

We follow a structured PRP (Product Requirements Process) workflow with role-based responsibilities:

### Quick Overview

1. **Branch per PRP**: Each PRP gets its own branch (`prp-016-feature-name`)
2. **Implement & Test**: Write code, add tests, lint/format
3. **Create PR**: Submit PR with CHANGELOG update
4. **Review & Merge**: Address review comments, merge when approved
5. **Post-Release**: Monitor deployment, run E2E tests, verify version
6. **QC Sign-Off**: Quality Control Engineer approves post-release checklist
7. **Next PRP**: Immediately start next PRP

### Roles

- **Developer**: Implementation, testing, code review
- **QC Engineer**: Post-release verification and quality sign-off
- **SRE**: Deployment monitoring and incident response
- **DevOps Engineer**: Infrastructure and GitOps
- **Tech Writer**: Documentation

See [AGENTS.md](AGENTS.md) for complete workflow details, role responsibilities, incident management, and post-release procedures.

## Architecture

See [AGENTS.md](AGENTS.md) for detailed architecture, PRPs, and development workflow.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for contribution guidelines.

## License

GNU Affero General Public License v3.0 (AGPL-3.0)

See [LICENSE](LICENSE) for full details.

## Contact

- Email: dcversus@gmail.com
- Repository: https://github.com/dcversus/dcmaidbot

---

*Nyaa~ Thank you for respecting privacy! 💕*
