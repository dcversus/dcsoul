# Contributing to DCMaidBot

> **🚨 IMPORTANT**: This is a LARGE, mature codebase with 221+ Python files and 63+ services already implemented. The system is 90% complete and production-ready. Please read the actual state carefully before making changes.

Thank you for your interest in contributing to DCMaidBot! This guide will help you get started with development, understand our architecture, and follow our contribution process.

## Table of Contents

1. [Project Reality Check](#project-reality-check)
2. [Quick Start Guide](#quick-start-guide)
3. [Development Setup](#development-setup)
4. [API & Features List](#api--features-list)
5. [Real Architecture & Codebase](#real-architecture--codebase)
6. [Contribution Process](#contribution-process)
7. [Code Quality Standards](#code-quality-standards)
8. [Testing Guidelines (⚠️ CRITICAL READ)](#testing-guidelines--️-critical-read)
9. [Documentation](#documentation)

## Project Reality Check

### What Actually Exists
- **221 Python files** across src/ with complete implementations
- **63+ services** including llm_service, memory_service, rag_service, etc.
- **Multi-platform support**: Telegram (aiogram), Discord (discord.py), HTTP API (FastAPI)
- **Production features**: Background processing, caching, migrations, monitoring
- **Advanced features**: MCP integration, emotional analysis (VAD), friendship system
- **Complete infrastructure**: Docker, Alembic migrations, Redis integration

### What DOESN'T Work Well
- **Unit tests**: 21 collection errors due to import path issues
- **Documentation**: Heavily outdated, describes planned features not actual implementation
- **PRP documents**: Often describe aspirational architecture, not real code structure
- **Testing strategy**: Documented as clean, actually has significant gaps

### What We Actually Need
1. **Fix existing tests** - Import errors, circular dependencies
2. **Update documentation** - Match docs to actual implementation
3. **Integration testing** - Verify the 90% implemented features actually work
4. **Minor feature additions** - Not major development, mostly integration

## Quick Start Guide

### Prerequisites

- Python 3.13+
- Git
- PostgreSQL (for production) or SQLite (for development)
- Docker (optional)

### Setup in 5 Minutes

1. **Fork and clone:**
   ```bash
   git clone https://github.com/YOUR_USERNAME/dcmaidbot.git
   cd dcmaidbot
   ```

2. **Install dependencies:**
   ```bash
   python -m pip install -e .
   ```

3. **Configure environment:**
   ```bash
   cp .env.example .env
   # Edit .env with your tokens and configuration
   ```

4. **Run in development mode:**
   ```bash
   ./run.sh dev
   ```

5. **Run tests:**
   ```bash
   ./run.sh test-unit  # ⚠️ Will show import errors, this is expected
   ```

That's it! You're ready to start developing. **Note**: The test failures are expected - we need help fixing them!

## Development Setup

### Local Development with SQLite (Fastest)

```bash
# Use SQLite for quick local development
export DATABASE_URL="sqlite+aiosqlite:///./dcmaidbot.db"
export TG_TOKEN="your_test_token"
export TG_ADMIN_IDS="your_admin_id"

# Run with polling (no webhooks needed)
./run.sh dev
```

### Local Development with PostgreSQL

```bash
# Start PostgreSQL
docker run -d --name dcmaidbot-db \
  -e POSTGRES_USER=dcmaidbot \
  -e POSTGRES_PASSWORD=dcmaidbot \
  -e POSTGRES_DB=dcmaidbot \
  -p 5432:5432 postgres:15

# Configure
export DATABASE_URL="postgresql://dcmaidbot:dcmaidbot@localhost:5432/dcmaidbot"
export TG_TOKEN="your_test_token"
export TG_ADMIN_IDS="your_admin_id"

# Run migrations and start
./run.sh dev
```

### Discord Development Setup

1. **Create Discord Application:**
   - Go to https://discord.com/developers/applications
   - Create New Application → Bot
   - Copy Application ID, Public Key, and Bot Token

2. **Configure Bot Intents:**
   ```env
   DISCORD_TOKEN=your_discord_bot_token
   DISCORD_APPLICATION_ID=your_application_id
   DISCORD_PUBLIC_KEY=your_public_key
   DISCORD_INTENTS=guilds,messages,message_content
   DISCORD_ADMIN_IDS=your_discord_user_id
   ```

3. **Enable Discord in .env:**
   ```env
   DISCORD_ENABLED=true
   DEFAULT_MESSAGING_PLATFORM=discord
   ```

4. **Run with Discord:**
   ```bash
   ./run.sh dev
   ```

### Development Commands

```bash
# Type checking
./run.sh types          # Run MyPy type checks

# Code quality
./run.sh check          # Run Ruff linting
./run.sh fix            # Auto-fix code style issues

# Testing
./run.sh test-unit      # Unit tests only (⚠️ Has 21 collection errors)
./run.sh test-e2e       # End-to-end tests (✅ Working)
./run.sh test           # All tests (will continue despite unit test failures)

# Development server
./run.sh dev            # Development with polling
./run.sh prod           # Production with webhooks

# Help
./run.sh help           # Show all commands
```

## API & Features List

### Core Platform Features

#### Messaging Platforms
- **Telegram**: Native bot with inline keyboards, callbacks, and web app support
- **Discord**: Slash commands, embeds, and rich interactions
- **Unified HTTP API**: Platform-agnostic REST endpoints

#### Directory Structure

```
src/
├── api/                          # API Layer (Controllers)
│   ├── handlers/                 # Message & HTTP handlers
│   │   ├── waifu.py             # LLM responses & personality
│   │   ├── admin.py             # Admin commands
│   │   ├── call.py              # Direct API testing
│   │   ├── nudge.py             # Agent notifications
│   │   ├── status.py            # System monitoring
│   │   ├── friends.py           # Friend system
│   │   ├── rag.py               # RAG commands
│   │   ├── discord_memory_commands.py  # Discord memory cmds
│   │   ├── notification_api.py  # Notification endpoints
│   │   ├── rag_api.py           # RAG HTTP API
│   │   └── waifu_enhanced.py    # Enhanced LLM handler
│   ├── middleware/              # Cross-cutting concerns
│   │   ├── admin_only.py        # Admin authentication
│   │   └── analytics.py         # Usage tracking
│   ├── routes.py                # FastAPI route definitions
│   └── bot.py                   # Multi-platform bot entry
│
├── core/                         # Core Business Logic
│   ├── models/                   # Domain Models (Entities)
│   │   ├── user.py              # User accounts & preferences
│   │   ├── message.py           # Chat messages
│   │   ├── memory.py            # Knowledge base
│   │   ├── joke.py              # Joke storage
│   │   ├── notification.py      # Notifications
│   │   ├── api_key.py           # API access keys
│   │   ├── friend.py            # Friend relationships
│   │   ├── admin_token.py       # Admin auth tokens
│   │   ├── app_version.py       # Version tracking
│   │   ├── chat_summary.py      # Conversation summaries
│   │   └── array_compatibility.py # JSON field compat
│   │
│   ├── services/                 # Application Services
│   │   ├── llm_service.py       # OpenAI GPT integration
│   │   ├── memory_service.py    # Memory CRUD & search
│   │   ├── rag_service.py       # Retrieval-augmented gen
│   │   ├── discord_service.py   # Discord bot integration
│   │   ├── message_service.py   # Message handling
│   │   ├── notification_engine.py # Smart notifications
│   │   ├── world_service.py     # Animal Crossing world
│   │   ├── analytics_service.py # Usage analytics
│   │   ├── auth_service.py      # Authentication
│   │   ├── api_key_service.py   # API key management
│   │   ├── database.py          # Database session
│   │   ├── redis_service.py     # Redis caching
│   │   ├── migration_service.py # DB migrations
│   │   └── [50+ more services]  # All business logic
│   │
│   ├── tools/                    # Domain Tools (DDD)
│   │   ├── memory_tools.py      # Memory management
│   │   ├── joke_tools.py        # Joke generation
│   │   ├── openai_search_tools.py # Web search
│   │   ├── status_tools.py      # Status commands
│   │   └── tool_executor.py     # Tool execution engine
│   │
│   ├── commands/                 # Command Registry
│   │   └── registry.py          # Command registration
│   │
│   ├── config/                   # Configuration
│   │   └── settings.py          # App settings
│   │
│   ├── mcp/                      # Model Context Protocol
│   │   └── server.py            # MCP server
│   │
│   └── protocols/                # Domain Protocols
│       └── database.py          # DB abstractions
│
├── infrastructure/               # Infrastructure Layer
│   ├── config/                  # Infrastructure config
│   │   └── settings.py          # Infrastructure settings
│   │
│   ├── database/                # Database infrastructure
│   │   └── service.py           # DB base service
│   │
│   ├── cache/                   # Caching
│   │   └── redis_service.py     # Redis implementation
│   │
│   └── auth/                    # Authentication
│       └── middleware.py        # Auth middleware
│
├── memory/                      # Memory Bounded Context
│   ├── domain/                  # Memory domain
│   │   └── models.py            # Memory domain models
│   │
│   └── infrastructure/          # Memory infrastructure
│       └── repositories.py      # Memory repositories
│
├── static/                      # Static Assets
│   ├── index.html              # Interactive landing
│   ├── index_static.html       # Static world viewer
│   ├── world_static.json       # World data
│   └── lilit-room.html         # 3D room viewer
│
└── tests/                       # Test Suite
    ├── unit/                    # Unit tests
    ├── e2e/                     # End-to-end tests
    ├── performance/            # Performance tests
    └── business/               # Business validation
```

### Key APIs

#### HTTP REST API
- `GET /` - Health check
- `POST /call` - Direct bot logic testing
- `POST /nudge` - Agent-to-admin notifications
- `GET /api/status` - System status
- `GET /api/analytics` - Usage analytics
- `POST /api/keys` - API key management

#### Platform APIs
- Telegram Bot API (aiogram)
- Discord Interactions API (discord.py)
- Unified messaging abstraction

## Real Architecture & Codebase

> **⚠️ IMPORTANT**: The following describes the ACTUAL implementation, not the aspirational architecture in PRPs

### Real Directory Structure (What Actually Exists)

```
src/                                      # 221+ Python files
├── api/                                   # ✅ Fully implemented
│   ├── handlers/                          # 20+ handler files
│   │   ├── admin.py                      # Admin commands
│   │   ├── call.py                       # Direct API testing
│   │   ├── discord.py                    # Discord integration
│   │   ├── event.py                      # Event handling
│   │   ├── friends.py                    # Friend system
│   │   ├── memory_commands.py            # Memory management
│   │   ├── nudge.py                      # Admin notifications
│   │   ├── rag_api.py                    # RAG HTTP endpoints
│   │   ├── status.py                     # System monitoring
│   │   ├── tools.py                      # Tool execution
│   │   ├── waifu.py                      # LLM responses
│   │   ├── webhook.py                    # Webhook handling
│   │   └── world.py                      # World generation
│   ├── middleware/                        # ✅ Implemented
│   │   ├── admin_only.py                 # Admin authentication
│   │   ├── analytics.py                  # Usage tracking
│   │   ├── auth.py                       # Authentication middleware
│   │   ├── prometheus_metrics.py         # Metrics collection
│   │   ├── rate_limit.py                 # Rate limiting
│   │   └── security_auth.py              # Security headers
│   ├── routes.py                          # ✅ FastAPI routes
│   └── bot.py                             # ✅ Multi-platform bot
│
├── core/                                  # ✅ 150+ files, complete
│   ├── models/                            # 25+ model files
│   │   ├── admin_token.py                # Admin auth tokens
│   │   ├── api_key.py                    # API key management
│   │   ├── app_version.py                # Version tracking
│   │   ├── chat_summary.py               # Conversation summaries
│   │   ├── event.py                      # Event storage
│   │   ├── fact.py                       # Fact storage
│   │   ├── friend.py                     # Friend relationships
│   │   ├── game_session.py               # Game sessions
│   │   ├── joke.py                       # Joke storage
│   │   ├── lesson.py                     # Lesson storage
│   │   ├── memory.py                     # Memory entities
│   │   ├── message.py                    # Message entities
│   │   ├── nudge_token.py                # Nudge tokens
│   │   ├── reminder.py                   # Reminder entities
│   │   ├── robo_friendship.py            # Robot friendships
│   │   ├── tool_execution.py             # Tool execution logs
│   │   ├── user.py                       # User accounts
│   │   └── [15 more model files]
│   │
│   ├── services/                          # 63+ service files
│   │   ├── admin_service.py              # Admin operations
│   │   ├── analytics_service.py          # Usage analytics
│   │   ├── api_key_service.py            # API key management
│   │   ├── auth_service.py               # Authentication
│   │   ├── background_summary_service.py # Background processing
│   │   ├── chat_history_service.py       # Chat management
│   │   ├── crypto_thoughts_service.py    # Crypto analysis
│   │   ├── discord_friends_service.py    # Discord friends
│   │   ├── discord_service.py            # Discord integration
│   │   ├── domik_service.py              # Domik integration
│   │   ├── embedding_service.py          # Text embeddings
│   │   ├── emotional_analysis_service.py # VAD emotions
│   │   ├── event_service.py              # Event handling
│   │   ├── global_chat_manager.py        # Multi-chat manager
│   │   ├── knowledge_graph_service.py    # Knowledge graphs
│   │   ├── llm_service.py                # OpenAI integration
│   │   ├── memory_service.py             # Memory management
│   │   ├── messenger_service.py          # Message handling
│   │   ├── mood_service.py               # Mood tracking
│   │   ├── notification_engine.py        # Notifications
│   │   ├── performance_service.py        # Performance monitoring
│   │   ├── rpg_service.py                # RPG gaming
│   │   ├── tool_registry.py              # Tool registration
│   │   ├── world_service.py              # World generation
│   │   └── [45 more service files]
│   │
│   ├── tools/                             # ✅ 15+ tool files
│   │   ├── auth_tools.py                 # Authentication tools
│   │   ├── domik_tool.py                 # Domik integration
│   │   ├── events_tool.py                # Event tools
│   │   ├── joke_tools.py                 # Joke generation
│   │   ├── lesson_tools.py               # Lesson management
│   │   ├── memory_tools.py               # Memory tools
│   │   ├── mcp_tool.py                   # MCP integration
│   │   ├── openai_search_tools.py        # Web search
│   │   ├── reminder_tool.py              # Reminder tools
│   │   ├── rpg_tool.py                   # RPG tools
│   │   ├── robo_friendship_tool.py       # Friendship tools
│   │   └── [5 more tool files]
│   │
│   ├── types/                             # ✅ 25+ type files
│   ├── commands/                          # ✅ Command registry
│   ├── config/                            # ✅ Configuration
│   ├── mcp/                               # ✅ Model Context Protocol
│   └── protocols/                         # ✅ Protocol definitions
│
├── infrastructure/                        # ✅ Infrastructure layer
│   ├── config/                            # Infrastructure config
│   ├── database/                          # Database services
│   ├── cache/                             # Caching layer
│   └── auth/                              # Auth infrastructure
│
├── memory/                                # ✅ Memory bounded context
│   ├── domain/                            # Memory domain
│   └── infrastructure/                    # Memory infrastructure
│
├── users/                                 # ✅ User bounded context
│   ├── domain/                            # User domain
│   └── infrastructure/                    # User infrastructure
│
├── messages/                              # ✅ Message bounded context
├── communication/                         # ✅ Communication layer
├── content/                               # ✅ Content management
├── observability/                         # ✅ Observability stack
│   ├── status/
│   │   └── enhanced.py                   # Enhanced status service
│   └── [10 more observability files]
│
├── background/                            # ✅ Background processing
│   ├── processors/                        # Background processors
│   └── workers/                           # Background workers
│
└── tests/                                # ✅ Test infrastructure
    ├── e2e/                               # ✅ 3 working E2E tests
    ├── unit/                              # ⚠️ 21 test files with import errors
    └── data/                              # ✅ Test data files
```

### What's Actually Implemented (Not Just Planned)

#### ✅ Fully Working Features
1. **Multi-Platform Support**
   - Telegram bot (aiogram) with inline keyboards
   - Discord bot (discord.py) with slash commands
   - HTTP REST API (FastAPI) for programmatic access
   - Unified message abstraction layer

2. **Advanced Memory System**
   - A-MEM (Advanced Memory) with Zettelkasten linking
   - Memory relations with strength scoring (0.0-100.0)
   - Memory compaction at 4000 token limit
   - Semantic search with embeddings
   - VAD emotional analysis attached to memories

3. **LLM Integration**
   - OpenAI GPT integration with streaming
   - Tool calling support
   - Personality system (kawaii waifu)
   - Context window management

4. **Enterprise Features**
   - API key authentication system
   - Admin token authentication
   - Rate limiting with Redis
   - Prometheus metrics
   - Background processing with message buffering

5. **Advanced Features**
   - MCP (Model Context Protocol) tools integration
   - Robo-friendship system with handshake protocol
   - VAD (Valence-Arousal-Dominance) emotion tracking
   - RPG gaming system
   - World generation (Animal Crossing style)
   - Joke generation with storage

#### ⚠️ Known Issues
1. **Test Infrastructure**: 21 collection errors due to import paths
2. **Documentation Gap**: PRPs describe aspirational architecture, not real implementation
3. **Missing Status Fields**: /status missing `total_summary` and `chat_summaries`

## C4 Architecture & Bounded Contexts

> **Note**: The following is the aspirational architecture from PRPs. See above for actual implementation.

### Context Map

```
┌─────────────────────────────────────────────────────────┐
│                    DCMaidBot System                    │
├─────────────────────────────────────────────────────────┤
│  ┌─────────────┐  ┌──────────────┐  ┌──────────────┐ │
│  │   Discord   │  │   Telegram   │  │ HTTP API     │ │
│  │   Context   │  │   Context    │  │   Context    │ │
│  │             │  │              │  │              │ │
│  │ - Slash Cmd │  │ - Bot Cmds   │  │ - REST API   │ │
│  │ - Embeds    │  │ - Keyboards  │  │ - Webhooks   │ │
│  └─────────────┘  └──────────────┘  └──────────────┘ │
│         │                 │                 │        │
│  ┌────────────────────────────────────────────────────┐ │
│  │              Application Layer                     │ │
│  │                                                    │ │
│  │  ┌─────────────┐  ┌──────────────┐  ┌─────────┐ │ │
│  │  │    LLM      │  │   Memory     │  │   RAG   │ │ │
│  │  │  Service    │  │   Service    │  │ Service │ │ │
│  │  └─────────────┘  └──────────────┘  └─────────┘ │ │
│  └────────────────────────────────────────────────────┘ │
│                           │                              │
│  ┌────────────────────────────────────────────────────┐ │
│  │               Domain Layer                          │ │
│  │                                                    │ │
│  │  ┌─────────────┐  ┌──────────────┐  ┌─────────┐ │ │
│  │  │   User      │  │   Message    │  │ Memory  │ │ │
│  │  │  Aggregate  │  │  Aggregate   │  │Aggregate │ │ │
│  │  └─────────────┘  └──────────────┘  └─────────┘ │ │
│  └────────────────────────────────────────────────────┘ │
│                           │                              │
│  ┌────────────────────────────────────────────────────┐ │
│  │            Infrastructure Layer                     │ │
│  │                                                    │ │
│  │  ┌─────────────┐  ┌──────────────┐  ┌─────────┐ │ │
│  │  │ PostgreSQL  │  │    Redis     │  │  Files  │ │ │
│  │  │  Database   │  │    Cache     │  │ Storage │ │ │
│  │  └─────────────┘  └──────────────┘  └─────────┘ │ │
│  └────────────────────────────────────────────────────┘ │
└─────────────────────────────────────────────────────────┘
```

### Bounded Contexts Glossary

#### 1. **Platform Context** (`src/api/`)
Manages platform-specific integrations with unified abstraction.

**Key Concepts:**
- **Platform Adapter**: Abstracts Telegram/Discord differences
- **Unified Message**: Common message format across platforms
- **Command Router**: Routes commands to appropriate handlers
- **Webhook Manager**: Manages webhook endpoints for each platform

**Core Files:**
- `src/api/bot.py` - Multi-platform bot orchestrator
- `src/api/handlers/` - Platform-specific message handlers
- `src/infrastructure/auth/middleware.py` - Cross-platform auth

#### 2. **Memory Context** (`src/core/services/memory_service.py`)
Knowledge management with Zettelkasten-inspired organization.

**Key Concepts:**
- **Memory**: Atomic knowledge unit with tags and relationships
- **Memory Graph**: Network of interconnected memories
- **Importance Score**: Automatic importance calculation based on usage
- **Matching Expression**: Natural language triggers for memory retrieval

**Core Files:**
- `src/core/models/memory.py` - Memory entity
- `src/core/services/memory_service.py` - Memory domain service
- `src/core/tools/memory_tools.py` - Memory management tools

#### 3. **LLM Context** (`src/core/services/llm_service.py`)
Large Language Model integration with personality and tool calling.

**Key Concepts:**
- **Persona**: Consistent bot personality (kawai waifu)
- **Tool Calling**: LLM can invoke bot tools autonomously
- **Context Window**: Managed conversation history
- **Streaming**: Real-time response streaming

**Core Files:**
- `src/core/services/llm_service.py` - LLM integration
- `src/core/models/message.py` - Message context
- `src/api/handlers/waifu.py` - Personality implementation

#### 4. **RAG Context** (`src/core/services/rag_service.py`)
Retrieval-Augmented Generation for knowledge-grounded responses.

**Key Concepts:**
- **Vector Store**: Semantic search using embeddings
- **Knowledge Base**: Indexed documents and memories
- **Hybrid Search**: Combines semantic and keyword search
- **Context Ranking**: Relevance scoring for retrieved content

**Core Files:**
- `src/core/services/rag_service.py` - RAG implementation
- `src/core/services/semantic_search_service.py` - Vector search
- `src/api/handlers/rag_api.py` - RAG HTTP endpoints

#### 5. **Notification Context** (`src/core/services/notification_engine.py`)
Intelligent multi-channel notification system.

**Key Concepts:**
- **Notification Rule**: User-defined notification preferences
- **Delivery Channel**: Telegram, Discord, Email, In-app
- **Quiet Hours**: Do-not-disturb time windows
- **Smart Scheduling**: AI-powered notification timing

**Core Files:**
- `src/core/models/notification.py` - Notification entity
- `src/core/services/notification_engine.py` - Notification engine
- `src/api/handlers/notification_api.py` - Notification API

#### 6. **Analytics Context** (`src/core/services/analytics_service.py`)
Usage tracking and business intelligence.

**Key Concepts:**
- **Event**: Trackable user interaction
- **Metric**: Quantitative measure (usage, engagement)
- **Funnel**: User journey through bot features
- **Retention**: User return rate analysis

**Core Files:**
- `src/core/models/stat.py` - Statistics entity
- `src/core/services/analytics_service.py` - Analytics service
- `src/api/middleware/analytics.py` - Event collection

#### 7. **Friend Context** (`src/api/handlers/friends.py`)
Friend system for trusted user access and privileges.

**Key Concepts:**
- **Friend Relationship**: Mutual trust between users
- **Trust Level**: Graduated access permissions
- **Friend API**: API access for friends
- **Social Graph**: Network of friend relationships

**Core Files:**
- `src/core/models/friend.py` - Friend entity
- `src/api/handlers/friends.py` - Friend management
- `src/core/services/friend_service.py` - Friend domain service

### Cross-Cutting Concerns

#### Authentication & Authorization
- **Admin System**: Role-based access control
- **API Keys**: Cryptographic API access tokens
- **Platform Auth**: Native platform authentication

#### Caching Strategy
- **Redis**: Session data, frequent queries
- **In-Memory**: LLM context, temporary state
- **File Cache**: Static assets, computed data

#### Error Handling
- **Graceful Degradation**: Feature fails safely
- **Error Recovery**: Automatic retry with backoff
- **User Feedback**: Clear error messages

## Contribution Process

### 1. Find or Create an Issue

- Check existing [Issues](https://github.com/dcversus/dcmaidbot/issues)
- Look for PRPs (Product Requirements Process) in `PRPs/` directory
- Create new issue with feature proposal

### 2. Create a Branch

```bash
# For PRP-XXX: Create feature branch
git checkout -b prp-xxx-feature-name

# For bug fixes: Create bugfix branch
git checkout -b bugfix/description-of-issue
```

### 3. Development Workflow

1. **Read the PRP**: Understand requirements and acceptance criteria
2. **Implement**: Write code following DDD patterns
3. **Test**: Add comprehensive tests
4. **Lint**: Ensure code quality standards
5. **Commit**: Write clear, atomic commits
6. **Push**: Update your fork

### 4. Code Quality Checklist

Before submitting PR:

```bash
# Run full quality check
./run.sh fix          # Fix formatting
./run.sh types        # Type checking
./run.sh test-unit    # Unit tests
./run.sh test-e2e     # E2E tests
```

Ensure:
- [ ] All tests pass
- [ ] No type errors
- [ ] No linting warnings
- [ ] Code follows patterns
- [ ] Documentation updated

### 5. Submit Pull Request

1. **Push to fork**:
   ```bash
   git push origin prp-xxx-feature-name
   ```

2. **Create PR**:
   - Go to GitHub → Pull Requests
   - Click "New Pull Request"
   - Use PRP-XXX in title
   - Fill description with DoD checklist

3. **PR Template**:
   ```markdown
   ## PRP-XXX: Feature Title

   ### Changes
   - [ ] Feature implemented
   - [ ] Tests added
   - [ ] Documentation updated

   ### DoD Checklist
   - [ ] All tests pass
   - [ ] Type checking passes
   - [ ] Linting passes
   - [ ] Manual testing done

   ### Testing
   - Unit tests: `./run.sh test-unit`
   - E2E tests: `./run.sh test-e2e`
   - Manual: Tested both platforms

   ### Related PRPs
   - PRP-XXX
   ```

### 6. Review Process

1. **Automated Review**:
   - CI/CD pipeline runs automatically
   - All checks must pass
   - Code coverage measured

2. **Human Review**:
   - Maintainer reviews code
   - Feedback provided
   - Updates requested as needed

3. **Approval**:
   - Vasilisa Versus gives final approval
   - PR merged to main
   - Deployed automatically

### 7. Post-Release

1. **Monitor**: Check deployment health
2. **Verify**: Test features in production
3. **Document**: Update any docs
4. **Celebrate**: 🎉 You've contributed!

## Code Quality Standards

### Type Safety

We use MyPy in strict mode:

```python
# Always add type hints
def process_message(message: Message) -> ProcessedMessage:
    return ProcessedMessage(
        id=message.id,
        content=message.text,
        timestamp=datetime.now(timezone.utc)
    )

# Use TypedDict for JSON data
class UserInfo(TypedDict):
    id: int
    username: str
    is_admin: bool
```

### Code Style

We use Ruff for formatting and linting:

```python
# Use f-strings for string formatting
name = "World"
print(f"Hello, {name}!")

# Prefer dataclasses for simple data
@dataclass
class Config:
    host: str
    port: int
    debug: bool = False

# Use async/await consistently
async def fetch_user(user_id: int) -> User:
    async with db.session() as session:
        return await session.get(User, user_id)
```

### Documentation

```python
def calculate_importance(
    memory: Memory,
    user_interactions: List[Interaction],
    time_decay: float = 0.95
) -> float:
    """Calculate memory importance score.

    Args:
        memory: The memory to score
        user_interactions: List of user interactions with memory
        time_decay: Decay factor per day (default: 0.95)

    Returns:
        Importance score between 0.0 and 1.0

    Example:
        >>> memory = Memory(content="important fact")
        >>> score = calculate_importance(memory, [])
        >>> print(f"Score: {score:.2f}")
    """
```

## Testing Guidelines (⚠️ CRITICAL READ)

### Real Testing Status (Not the Ideal Version)

#### ✅ Working Tests (E2E)
- **3 core E2E tests** are functional and validate real behavior
- `test_conversation_journey.py`: Tests 200+ message conversations
- `test_status_check.py`: Validates /status endpoint completeness
- `test_integrations.py`: Tests webhook, event storage, MCP integration
- **LLM Judge evaluation**: Working when OPENAI_API_KEY is set

#### ⚠️ Broken Tests (Unit)
```bash
# Current issues (21 collection errors)
ERROR collecting tests/unit/test_admin_service.py
ImportError: cannot import name 'AdminService' from partially initialized module

ERROR collecting tests/unit/test_memory_service.py
ModuleNotFoundError: No module named 'src.core.services.database'

ERROR collecting tests/unit/test_robo_friendship_service.py
ImportError: cannot import name 'RoboFriendshipService' from 'src.core.services.robo_friendship_service'
```

#### What Needs Fixing
1. **Import path resolution**: Tests using wrong import paths
2. **Circular dependencies**: Services importing each other
3. **Missing test setup**: No proper conftest.py for imports
4. **Test database setup**: Issues with test database initialization

### Test Structure (When Fixed)

```python
# tests/unit/test_memory_service.py
import pytest
from src.core.services.memory_service import MemoryService

class TestMemoryService:
    @pytest.fixture
    def service(self, db_session):
        return MemoryService(db_session)

    @pytest.fixture
    def sample_memory(self):
        return MemoryCreate(
            content="Test memory",
            category="test",
            tags=["test", "unit"]
        )

    async def test_create_memory(self, service, sample_memory):
        """Test memory creation."""
        result = await service.create_memory(sample_memory)

        assert result.id is not None
        assert result.content == sample_memory.content
        assert result.category == sample_memory.category
```

### E2E Testing

```python
# tests/e2e/test_conversation_journey.py
async def test_full_conversation_journey():
    """Test complete user journey."""

    # 1. Start conversation
    response = await send_message("/start")
    assert "welcome" in response.text.lower()

    # 2. Add memory
    response = await send_message("/add_memory Test fact")
    assert "saved" in response.text.lower()

    # 3. Search memory
    response = await send_message("/search Test")
    assert "fact" in response.text

    # 4. Generate joke
    response = await send_message("Tell me a joke")
    assert len(response.text) > 0
```

### LLM Judge Testing

We use AI to validate bot behavior:

```python
# tests/llm_judge.py
async def judge_response(prompt: str, response: str) -> Judgment:
    """Use LLM to evaluate response quality."""

    judgment = await openai.ChatCompletion.acreate(
        model="gpt-4",
        messages=[{
            "role": "system",
            "content": f"Evaluate this bot response:\n\nUser: {prompt}\n\nBot: {response}"
        }]
    )

    return Judgment(
        score=judgment.score,
        reasoning=judgment.reasoning,
        passed=judgment.score > 0.7
    )
```

## Documentation

### Documentation Reality Check

#### ✅ Actually Exists
- **tests/README.md**: Comprehensive testing strategy (updated to match reality)
- **AGENTS.md**: Agent workflow system (mostly aspirational)
- **CHANGELOG.md**: Version history
- **Dockerfile**: Production deployment
- **.env.example**: Environment configuration

#### ⚠️ Heavily Outdated
- **Most PRP documents**: Describe aspirational architecture, not actual implementation
- **API documentation**: Describes planned endpoints, not real ones
- **Architecture docs**: Show clean architecture that doesn't match codebase
- **Development guides**: Reference services that don't exist or have different names

#### What We Actually Need
1. **Update PRPs** to reflect real implementation status
2. **Fix API documentation** to match actual handlers
3. **Create accurate architecture diagrams** of real code structure
4. **Document the actual features** that are implemented

### Code Documentation

- Use docstrings for all public functions
- Include type hints everywhere
- Document complex algorithms
- Add examples for non-obvious code

### API Documentation

- OpenAPI/Swagger for REST API (partial - needs updates)
- Command reference for bots (partial)
- Environment variable reference (current)
- Deployment guides (Dockerfile exists)

### Architecture Documentation

- Real architecture (see Real Architecture & Codebase section above)
- PRP documents in `PRPs/` (needs major updates)
- No decision records (ADRs) - these don't exist
- Development guides (outdated)

## Getting Help

1. **Read this guide** - Most questions are answered here
2. **Check PRPs** - Product requirements in `PRPs/` directory
3. **Search Issues** - Similar problems may have solutions
4. **Ask in Discord** - For real-time help
5. **Create Issue** - For bugs or feature requests

## Recognition

Contributors are credited in:
- README.md Contributors section
- CHANGELOG.md for each release
- Annual contribution summary

Special recognition for:
- 🏆 Top contributors by commits
- 🌟 Bug bounty hunters
- 📚 Documentation improvements
- 🎨 UI/UX enhancements

---

Thank you for contributing to DCMaidBot! Every contribution helps make the project better.

Remember: We're all here to learn and have fun. Be kind, be patient, and keep coding! 💜
