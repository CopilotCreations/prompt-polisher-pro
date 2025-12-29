"""Main entrypoint for Prompt Polisher Pro Discord bot."""

import asyncio
import logging
import signal
import sys
from typing import NoReturn

from .config import load_config
from .discord.bot import PromptPolisherBot

logger = logging.getLogger(__name__)


def handle_shutdown(signum, frame) -> NoReturn:
    """Handle shutdown signals gracefully."""
    logger.info(f"Received signal {signum}, shutting down...")
    sys.exit(0)


async def main() -> None:
    """Main entry point for the bot."""
    # Load configuration
    try:
        config = load_config()
    except ValueError as e:
        print(f"Configuration error: {e}", file=sys.stderr)
        sys.exit(1)
    
    logger.info("Starting Prompt Polisher Pro")
    logger.info(f"Database path: {config.database_path}")
    logger.info(f"Session timeout: {config.session_timeout_minutes} minutes")
    logger.info(f"Max clarification loops: {config.max_clarification_loops}")
    
    # Create bot instance
    bot = PromptPolisherBot(
        openai_api_key=config.openai_api_key,
        openai_base_url=config.openai_base_url,
        db_path=config.database_path,
        session_timeout_minutes=config.session_timeout_minutes,
    )
    
    # Set up signal handlers
    signal.signal(signal.SIGINT, handle_shutdown)
    signal.signal(signal.SIGTERM, handle_shutdown)
    
    # Run the bot
    try:
        await bot.start(config.discord_bot_token)
    except Exception as e:
        logger.exception(f"Bot crashed: {e}")
        sys.exit(1)
    finally:
        await bot.close()


def run() -> None:
    """Run the bot using asyncio."""
    asyncio.run(main())


if __name__ == "__main__":
    run()
