# Prompt Polisher Pro

A Discord bot that transforms rough project ideas into **world-class, agent-ready implementation prompts** suitable for GitHub Copilot and similar AI coding assistants.

## Overview

Prompt Polisher Pro is a **planning engine** that conducts a structured, multi-step conversation to:

1. Understand your project idea
2. Ask targeted clarifying questions
3. Freeze scope with your confirmation
4. Generate a complete, unambiguous implementation prompt

The output is designed for **direct handoff to autonomous coding agents**.

## Features

- **State-Machine Driven**: Explicit states ensure no steps are skipped
- **Discord Native**: Private threads for focused planning sessions
- **Clarification Engine**: Questions mapped to 5 key dimensions
- **Quality Gate**: Validates prompts before output
- **Persistence**: SQLite database for session recovery
- **Safety Guardrails**: Content filtering and rate limiting

## State Machine

```
INIT → INTAKE → CLARIFICATION ↔ SCOPE_FREEZE → COMPILATION → QUALITY_GATE → FINAL_OUTPUT → COMPLETED
                     ↑               ↓
                     └───────────────┘
```

| State | Description |
|-------|-------------|
| INIT | Session created |
| INTAKE | Acknowledge idea, explain process |
| CLARIFICATION | Ask targeted questions (can loop) |
| SCOPE_FREEZE | Present scope summary, await confirmation |
| COMPILATION | Generate structured prompt (internal) |
| QUALITY_GATE | Validate completeness (internal) |
| FINAL_OUTPUT | Post pinned prompt, lock thread |
| COMPLETED | Session finished |
| ABANDONED | Session timed out |

## Clarification Dimensions

Questions are organized across five dimensions:

1. **Problem Definition** - What problem, for whom
2. **Functional Scope** - Features in/out of scope
3. **Technical Constraints** - Languages, frameworks, APIs
4. **Operational Constraints** - Deployment, security, scaling
5. **Agent Execution Requirements** - Output format, patterns, testing

## Final Prompt Format

Every polished prompt follows this structure:

```markdown
# ROLE
# OBJECTIVE
# NON-GOALS
# FUNCTIONAL REQUIREMENTS
# TECHNICAL REQUIREMENTS
# ARCHITECTURE GUIDELINES
# DATA MODELS
# EDGE CASES & FAILURE MODES
# TESTING REQUIREMENTS
# DELIVERY FORMAT
```

## Quick Start

### Prerequisites

- Python 3.11+
- Discord Bot Token ([create one](https://discord.com/developers/applications))
- OpenAI API Key

### Installation

1. Clone the repository:
```bash
git clone https://github.com/your-org/prompt-polisher-pro.git
cd prompt-polisher-pro
```

2. Create virtual environment:
```bash
python -m venv venv
source venv/bin/activate  # Linux/macOS
# or
.\venv\Scripts\activate   # Windows
```

3. Install dependencies:
```bash
pip install -r requirements.txt
pip install -e .
```

4. Configure environment:
```bash
cp .env.example .env
# Edit .env with your tokens
```

5. Run the bot:
```bash
prompt-polisher
```

### Docker Deployment

```bash
# Build and run with Docker Compose
docker-compose up -d

# View logs
docker-compose logs -f
```

## Discord Setup

### Bot Permissions

Your bot needs these permissions:
- Send Messages
- Create Public Threads
- Create Private Threads
- Send Messages in Threads
- Manage Threads
- Read Message History
- Add Reactions

### Invite URL

Use this OAuth2 URL template:
```
https://discord.com/api/oauth2/authorize?client_id=YOUR_CLIENT_ID&permissions=326417591296&scope=bot%20applications.commands
```

## Usage

1. In any text channel, run `/polish`
2. Describe your project idea in the prompt
3. Answer clarifying questions in the private thread
4. Confirm the scope summary
5. Receive your polished prompt (pinned in thread)

### Example Session

```
User: /polish idea:"I want to build a CLI tool for managing my dotfiles"

Bot: 🔮 Welcome to your polishing session!
     I'll help transform your idea into an agent-ready prompt.
     Let me ask a few questions to clarify the scope.

Bot: **Problem Definition**
     1. What dotfiles do you need to manage?
     2. What's your current pain point with managing them?
     
     **Technical Constraints**
     3. What programming language should this be written in?
     4. Which operating systems must be supported?

User: I manage .bashrc, .vimrc, and git config. I want to
      sync them across machines. Python would be great.
      Linux and macOS.

Bot: READY_FOR_SCOPE_FREEZE
     
     **SCOPE SUMMARY**
     [Detailed scope summary...]
     
     Please confirm this scope is correct by typing "confirm".

User: confirm

Bot: ✅ Scope confirmed! Compiling your polished prompt...

Bot: ✨ Your polished prompt is ready!
     [Pinned markdown prompt]
     
     ───────────────────────
     ✅ Session Complete
     [Thread locked]
```

## Configuration

| Environment Variable | Required | Default | Description |
|---------------------|----------|---------|-------------|
| DISCORD_BOT_TOKEN | Yes | - | Discord bot token |
| OPENAI_API_KEY | Yes | - | OpenAI API key |
| OPENAI_BASE_URL | No | - | Custom API URL (Azure, etc.) |
| DATABASE_PATH | No | data/prompt_polisher.db | SQLite database path |
| SESSION_TIMEOUT_MINUTES | No | 60 | Session inactivity timeout |
| MAX_CLARIFICATION_LOOPS | No | 10 | Max Q&A rounds before timeout |
| LOG_LEVEL | No | INFO | Logging level |

## Architecture

```
prompt_polisher/
├── core/
│   ├── state_machine.py    # State machine implementation
│   ├── models.py           # Domain models
│   ├── clarification_engine.py  # Question generation
│   └── quality_gate.py     # Prompt validation
├── discord/
│   ├── bot.py              # Discord bot
│   └── thread_manager.py   # Thread lifecycle
├── llm/
│   ├── client.py           # GPT-5.2 client
│   └── prompts.py          # System prompts
├── persistence/
│   ├── database.py         # SQLite connection
│   └── repository.py       # Session persistence
├── config.py               # Configuration management
└── main.py                 # Entrypoint
```

## Safety & Guardrails

- **Content Filtering**: Rejects requests for malware/exploit development
- **Defensive Security Allowed**: Permits legitimate security tooling
- **Rate Limiting**: Max 10 clarification loops per session
- **Session Timeout**: Auto-abandons inactive sessions after 60 minutes
- **Thread Locking**: Prevents modification after completion

## Development

### Running Tests

```bash
pip install -e ".[dev]"
pytest tests/ -v
```

### Code Style

```bash
# Format code
black src/

# Lint
ruff check src/

# Type check
mypy src/
```

## License

MIT License - see LICENSE file for details.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Run tests and linting
5. Submit a pull request

## Support

- Open an issue for bugs or feature requests
- Join our Discord server for community support
