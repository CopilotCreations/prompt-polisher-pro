"""Configuration management for Prompt Therapy."""

import os
import logging
from dataclasses import dataclass, field
from typing import Optional
from pathlib import Path

logger = logging.getLogger(__name__)


@dataclass
class Config:
    """Application configuration loaded from environment variables.
    
    Required environment variables:
    - DISCORD_BOT_TOKEN: Discord bot token
    - OPENAI_API_KEY: OpenAI API key for GPT-5.2
    
    Optional environment variables:
    - OPENAI_BASE_URL: Custom OpenAI API base URL
    - DATABASE_PATH: Path to SQLite database file
    - SESSION_TIMEOUT_MINUTES: Session timeout in minutes
    - LOG_LEVEL: Logging level (DEBUG, INFO, WARNING, ERROR)
    - MAX_CLARIFICATION_LOOPS: Maximum clarification rounds
    """
    
    # Required
    discord_bot_token: str
    openai_api_key: str
    
    # Optional with defaults
    openai_base_url: Optional[str] = None
    database_path: str = "data/prompt_therapy.db"
    session_timeout_minutes: int = 60
    log_level: str = "INFO"
    max_clarification_loops: int = 10
    
    @classmethod
    def from_env(cls) -> "Config":
        """Load configuration from environment variables.
        
        Reads required and optional configuration values from environment
        variables and constructs a Config instance.
        
        Returns:
            Config: A new Config instance populated from environment variables.
        
        Raises:
            ValueError: If required environment variables (DISCORD_BOT_TOKEN,
                OPENAI_API_KEY) are missing.
        """
        # Required variables
        discord_token = os.getenv("DISCORD_BOT_TOKEN")
        openai_key = os.getenv("OPENAI_API_KEY")
        
        missing = []
        if not discord_token:
            missing.append("DISCORD_BOT_TOKEN")
        if not openai_key:
            missing.append("OPENAI_API_KEY")
        
        if missing:
            raise ValueError(
                f"Missing required environment variables: {', '.join(missing)}"
            )
        
        return cls(
            discord_bot_token=discord_token,
            openai_api_key=openai_key,
            openai_base_url=os.getenv("OPENAI_BASE_URL"),
            database_path=os.getenv("DATABASE_PATH", "data/prompt_therapy.db"),
            session_timeout_minutes=int(
                os.getenv("SESSION_TIMEOUT_MINUTES", "60")
            ),
            log_level=os.getenv("LOG_LEVEL", "INFO").upper(),
            max_clarification_loops=int(
                os.getenv("MAX_CLARIFICATION_LOOPS", "10")
            ),
        )
    
    def ensure_data_directory(self) -> None:
        """Ensure the data directory exists.
        
        Creates the parent directory of the database path if it does not
        already exist, including any intermediate directories.
        """
        db_path = Path(self.database_path)
        db_path.parent.mkdir(parents=True, exist_ok=True)
    
    def configure_logging(self) -> None:
        """Configure application logging.
        
        Sets up the logging system with a standardized format, applies the
        configured log level, and reduces verbosity of discord.py loggers.
        """
        log_format = (
            "%(asctime)s | %(levelname)-8s | %(name)s | %(message)s"
        )
        
        logging.basicConfig(
            level=getattr(logging, self.log_level),
            format=log_format,
            handlers=[
                logging.StreamHandler(),
            ],
        )
        
        # Reduce noise from discord.py
        logging.getLogger("discord").setLevel(logging.WARNING)
        logging.getLogger("discord.http").setLevel(logging.WARNING)
        
        logger.info(f"Logging configured at {self.log_level} level")


def load_config() -> Config:
    """Load and validate configuration.
    
    Loads configuration from environment variables, ensures the data
    directory exists, and configures application logging.
    
    Returns:
        Config: A fully initialized and validated Config instance.
    
    Raises:
        ValueError: If required environment variables are missing.
    """
    config = Config.from_env()
    config.ensure_data_directory()
    config.configure_logging()
    return config
