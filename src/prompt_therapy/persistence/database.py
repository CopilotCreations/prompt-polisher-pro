"""SQLite database layer for Prompt Therapy.

Design Decision: SQLite is chosen over PostgreSQL because:
1. Zero external dependencies - runs embedded
2. Sufficient for Discord bot scale (single server, sequential writes)
3. Simpler deployment - no database server required
4. File-based - easy backup and migration
5. ACID compliant for data integrity

For scaling beyond ~1000 concurrent users, migrate to PostgreSQL.
"""

import sqlite3
import json
import logging
from pathlib import Path
from contextlib import contextmanager
from typing import Optional, Generator
from datetime import datetime

logger = logging.getLogger(__name__)


class Database:
    """SQLite database connection and schema management."""
    
    SCHEMA_VERSION = 1
    
    def __init__(self, db_path: str = "prompt_therapy.db"):
        """Initialize the database connection and ensure schema is up to date.

        Args:
            db_path: Path to the SQLite database file. Defaults to
                "prompt_therapy.db" in the current directory.
        """
        self.db_path = Path(db_path)
        self._ensure_schema()
    
    @contextmanager
    def connection(self) -> Generator[sqlite3.Connection, None, None]:
        """Get a database connection with proper cleanup.

        Yields:
            A configured SQLite connection with Row factory and foreign keys
            enabled. The connection uses WAL journal mode for better
            concurrent read/write performance.

        Raises:
            sqlite3.Error: If database connection or operations fail.
        """
        conn = sqlite3.connect(
            str(self.db_path),
            detect_types=sqlite3.PARSE_DECLTYPES | sqlite3.PARSE_COLNAMES,
        )
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        conn.execute("PRAGMA journal_mode = WAL")  # Better concurrent read/write
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()
    
    def _ensure_schema(self) -> None:
        """Create or migrate database schema.

        Checks the current schema version and applies any pending migrations.
        Creates the schema_version table if it doesn't exist.
        """
        with self.connection() as conn:
            # Schema version tracking
            conn.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER PRIMARY KEY
                )
            """)
            
            # Check current version
            cursor = conn.execute("SELECT MAX(version) FROM schema_version")
            current_version = cursor.fetchone()[0] or 0
            
            if current_version < self.SCHEMA_VERSION:
                self._create_tables(conn)
                conn.execute(
                    "INSERT INTO schema_version (version) VALUES (?)",
                    (self.SCHEMA_VERSION,)
                )
                logger.info(f"Database schema updated to version {self.SCHEMA_VERSION}")
    
    def _create_tables(self, conn: sqlite3.Connection) -> None:
        """Create all database tables.

        Creates the sessions, conversation_messages, and clarification_questions
        tables along with their indexes.

        Args:
            conn: Active SQLite database connection to use for table creation.
        """
        
        # Sessions table - main session storage
        conn.execute("""
            CREATE TABLE IF NOT EXISTS sessions (
                session_id TEXT PRIMARY KEY,
                thread_id TEXT NOT NULL UNIQUE,
                user_id TEXT NOT NULL,
                guild_id TEXT NOT NULL,
                initial_idea TEXT NOT NULL,
                state_machine_data TEXT NOT NULL,
                scope_summary TEXT,
                scope_confirmed INTEGER DEFAULT 0,
                polished_prompt TEXT,
                clarification_loop_count INTEGER DEFAULT 0,
                max_clarification_loops INTEGER DEFAULT 10,
                created_at TIMESTAMP NOT NULL,
                updated_at TIMESTAMP NOT NULL
            )
        """)
        
        # Conversation history table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS conversation_messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                state_at_time TEXT,
                timestamp TIMESTAMP NOT NULL,
                FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                    ON DELETE CASCADE
            )
        """)
        
        # Clarification questions table
        conn.execute("""
            CREATE TABLE IF NOT EXISTS clarification_questions (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                question TEXT NOT NULL,
                dimension TEXT NOT NULL,
                priority INTEGER NOT NULL,
                answered INTEGER DEFAULT 0,
                answer TEXT,
                FOREIGN KEY (session_id) REFERENCES sessions(session_id)
                    ON DELETE CASCADE
            )
        """)
        
        # Indexes for common queries
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_sessions_thread_id 
            ON sessions(thread_id)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_sessions_user_id 
            ON sessions(user_id)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_messages_session_id 
            ON conversation_messages(session_id)
        """)
        conn.execute("""
            CREATE INDEX IF NOT EXISTS idx_questions_session_id 
            ON clarification_questions(session_id)
        """)
        
        logger.info("Database tables created successfully")
