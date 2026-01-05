"""Repository pattern for session persistence."""

import json
import logging
from datetime import datetime
from typing import Optional
from uuid import uuid4

from .database import Database
from ..core.models import (
    Session,
    ConversationMessage,
    ClarificationQuestion,
    ClarificationDimension,
    PolishedPrompt,
)
from ..core.state_machine import State, StateMachine

logger = logging.getLogger(__name__)


class SessionRepository:
    """Repository for managing session persistence.
    
    Handles all CRUD operations for sessions and related data.
    """
    
    def __init__(self, database: Database):
        """Initialize the session repository.
        
        Args:
            database: Database instance for persistence operations.
        """
        self.db = database
    
    def create_session(
        self,
        thread_id: str,
        user_id: str,
        guild_id: str,
        initial_idea: str,
    ) -> Session:
        """Create a new polishing session.
        
        Args:
            thread_id: Discord thread ID
            user_id: Discord user ID
            guild_id: Discord guild ID
            initial_idea: The user's initial project idea
            
        Returns:
            The created Session object
        """
        session_id = str(uuid4())
        now = datetime.utcnow()
        
        # Initialize state machine
        state_machine = StateMachine(State.INIT)
        
        session = Session(
            session_id=session_id,
            thread_id=thread_id,
            user_id=user_id,
            guild_id=guild_id,
            initial_idea=initial_idea,
            state_machine_data=state_machine.serialize(),
            created_at=now,
            updated_at=now,
        )
        
        with self.db.connection() as conn:
            conn.execute("""
                INSERT INTO sessions (
                    session_id, thread_id, user_id, guild_id, initial_idea,
                    state_machine_data, scope_confirmed, clarification_loop_count,
                    max_clarification_loops, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                session.session_id,
                session.thread_id,
                session.user_id,
                session.guild_id,
                session.initial_idea,
                json.dumps(session.state_machine_data),
                0,
                session.clarification_loop_count,
                session.max_clarification_loops,
                session.created_at,
                session.updated_at,
            ))
        
        logger.info(f"Created session {session_id} for thread {thread_id}")
        return session
    
    def get_session(self, session_id: str) -> Optional[Session]:
        """Get a session by ID.
        
        Args:
            session_id: The session ID
            
        Returns:
            Session object or None if not found
        """
        with self.db.connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM sessions WHERE session_id = ?",
                (session_id,)
            )
            row = cursor.fetchone()
            
            if not row:
                return None
            
            return self._row_to_session(conn, row)
    
    def get_session_by_thread(self, thread_id: str) -> Optional[Session]:
        """Get a session by Discord thread ID.
        
        Args:
            thread_id: The Discord thread ID
            
        Returns:
            Session object or None if not found
        """
        with self.db.connection() as conn:
            cursor = conn.execute(
                "SELECT * FROM sessions WHERE thread_id = ?",
                (thread_id,)
            )
            row = cursor.fetchone()
            
            if not row:
                return None
            
            return self._row_to_session(conn, row)
    
    def update_session(self, session: Session) -> None:
        """Update an existing session.
        
        Args:
            session: The session to update
        """
        session.updated_at = datetime.utcnow()
        
        with self.db.connection() as conn:
            conn.execute("""
                UPDATE sessions SET
                    state_machine_data = ?,
                    scope_summary = ?,
                    scope_confirmed = ?,
                    polished_prompt = ?,
                    clarification_loop_count = ?,
                    updated_at = ?
                WHERE session_id = ?
            """, (
                json.dumps(session.state_machine_data),
                session.scope_summary,
                1 if session.scope_confirmed else 0,
                json.dumps(session.polished_prompt.to_dict()) 
                    if session.polished_prompt else None,
                session.clarification_loop_count,
                session.updated_at,
                session.session_id,
            ))
            
            # Update conversation messages
            self._sync_messages(conn, session)
            
            # Update clarification questions
            self._sync_questions(conn, session)
        
        logger.debug(f"Updated session {session.session_id}")
    
    def delete_session(self, session_id: str) -> bool:
        """Delete a session and all related data.
        
        Args:
            session_id: The session ID to delete
            
        Returns:
            True if deleted, False if not found
        """
        with self.db.connection() as conn:
            cursor = conn.execute(
                "DELETE FROM sessions WHERE session_id = ?",
                (session_id,)
            )
            deleted = cursor.rowcount > 0
        
        if deleted:
            logger.info(f"Deleted session {session_id}")
        return deleted
    
    def add_message(
        self,
        session_id: str,
        role: str,
        content: str,
        state: str,
    ) -> None:
        """Add a message to a session's conversation history.
        
        Args:
            session_id: The session ID
            role: Message role (user, assistant, system)
            content: Message content
            state: Current state when message was sent
        """
        with self.db.connection() as conn:
            conn.execute("""
                INSERT INTO conversation_messages 
                (session_id, role, content, state_at_time, timestamp)
                VALUES (?, ?, ?, ?, ?)
            """, (
                session_id,
                role,
                content,
                state,
                datetime.utcnow(),
            ))
    
    def add_clarification_questions(
        self,
        session_id: str,
        questions: list[ClarificationQuestion],
    ) -> None:
        """Add clarification questions to a session.
        
        Args:
            session_id: The session ID
            questions: List of questions to add
        """
        with self.db.connection() as conn:
            for q in questions:
                conn.execute("""
                    INSERT INTO clarification_questions
                    (session_id, question, dimension, priority, answered, answer)
                    VALUES (?, ?, ?, ?, ?, ?)
                """, (
                    session_id,
                    q.question,
                    q.dimension.name,
                    q.priority,
                    1 if q.answered else 0,
                    q.answer,
                ))
    
    def get_abandoned_sessions(
        self,
        timeout_minutes: int = 60,
    ) -> list[Session]:
        """Get sessions that have timed out.
        
        Args:
            timeout_minutes: Minutes after which a session is considered abandoned
            
        Returns:
            List of abandoned sessions
        """
        cutoff = datetime.utcnow()
        
        with self.db.connection() as conn:
            cursor = conn.execute("""
                SELECT * FROM sessions 
                WHERE updated_at < datetime('now', ?)
                AND json_extract(state_machine_data, '$.state') NOT IN 
                    ('COMPLETED', 'ABANDONED')
            """, (f'-{timeout_minutes} minutes',))
            
            sessions = []
            for row in cursor.fetchall():
                sessions.append(self._row_to_session(conn, row))
            
            return sessions
    
    def _row_to_session(
        self, 
        conn, 
        row: dict,
    ) -> Session:
        """Convert a database row to a Session object.
        
        Args:
            conn: Active database connection.
            row: Dictionary containing session data from the database.
            
        Returns:
            Session object populated with data from the row and related tables.
        """
        session_id = row["session_id"]
        
        # Load conversation messages
        msg_cursor = conn.execute(
            "SELECT * FROM conversation_messages WHERE session_id = ? ORDER BY timestamp",
            (session_id,)
        )
        messages = [
            ConversationMessage(
                role=m["role"],
                content=m["content"],
                timestamp=m["timestamp"],
                state_at_time=m["state_at_time"],
            )
            for m in msg_cursor.fetchall()
        ]
        
        # Load clarification questions
        q_cursor = conn.execute(
            "SELECT * FROM clarification_questions WHERE session_id = ?",
            (session_id,)
        )
        questions = [
            ClarificationQuestion(
                question=q["question"],
                dimension=ClarificationDimension[q["dimension"]],
                priority=q["priority"],
                answered=bool(q["answered"]),
                answer=q["answer"],
            )
            for q in q_cursor.fetchall()
        ]
        
        # Parse polished prompt if exists
        polished_prompt = None
        if row["polished_prompt"]:
            polished_prompt = PolishedPrompt.from_dict(
                json.loads(row["polished_prompt"])
            )
        
        return Session(
            session_id=row["session_id"],
            thread_id=row["thread_id"],
            user_id=row["user_id"],
            guild_id=row["guild_id"],
            initial_idea=row["initial_idea"],
            state_machine_data=json.loads(row["state_machine_data"]),
            conversation_history=messages,
            clarification_questions=questions,
            scope_summary=row["scope_summary"],
            scope_confirmed=bool(row["scope_confirmed"]),
            polished_prompt=polished_prompt,
            created_at=row["created_at"],
            updated_at=row["updated_at"],
            clarification_loop_count=row["clarification_loop_count"],
            max_clarification_loops=row["max_clarification_loops"],
        )
    
    def _sync_messages(self, conn, session: Session) -> None:
        """Sync conversation messages to database.
        
        Args:
            conn: Active database connection.
            session: Session object containing messages to sync.
        """
        # Get existing message count
        cursor = conn.execute(
            "SELECT COUNT(*) FROM conversation_messages WHERE session_id = ?",
            (session.session_id,)
        )
        existing_count = cursor.fetchone()[0]
        
        # Only add new messages
        new_messages = session.conversation_history[existing_count:]
        for msg in new_messages:
            conn.execute("""
                INSERT INTO conversation_messages 
                (session_id, role, content, state_at_time, timestamp)
                VALUES (?, ?, ?, ?, ?)
            """, (
                session.session_id,
                msg.role,
                msg.content,
                msg.state_at_time,
                msg.timestamp,
            ))
    
    def _sync_questions(self, conn, session: Session) -> None:
        """Sync clarification questions to database.
        
        Args:
            conn: Active database connection.
            session: Session object containing questions to sync.
        """
        # Delete and re-insert (simpler than tracking changes)
        conn.execute(
            "DELETE FROM clarification_questions WHERE session_id = ?",
            (session.session_id,)
        )
        
        for q in session.clarification_questions:
            conn.execute("""
                INSERT INTO clarification_questions
                (session_id, question, dimension, priority, answered, answer)
                VALUES (?, ?, ?, ?, ?, ?)
            """, (
                session.session_id,
                q.question,
                q.dimension.name,
                q.priority,
                1 if q.answered else 0,
                q.answer,
            ))
