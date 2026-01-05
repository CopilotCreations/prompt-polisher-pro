"""Core domain models for Prompt Therapy."""

from dataclasses import dataclass, field
from datetime import datetime
from enum import Enum, auto
from typing import Optional
import json


class ClarificationDimension(Enum):
    """The five dimensions for clarifying questions."""
    
    PROBLEM_DEFINITION = auto()
    FUNCTIONAL_SCOPE = auto()
    TECHNICAL_CONSTRAINTS = auto()
    OPERATIONAL_CONSTRAINTS = auto()
    AGENT_EXECUTION_REQUIREMENTS = auto()
    
    @property
    def description(self) -> str:
        """Get human-readable description of this dimension.

        Returns:
            str: A descriptive string explaining what this dimension covers.
        """
        descriptions = {
            self.PROBLEM_DEFINITION: "Understanding the core problem being solved",
            self.FUNCTIONAL_SCOPE: "Features, capabilities, and user interactions",
            self.TECHNICAL_CONSTRAINTS: "Languages, frameworks, APIs, and integrations",
            self.OPERATIONAL_CONSTRAINTS: "Deployment, scaling, security, and compliance",
            self.AGENT_EXECUTION_REQUIREMENTS: "How an AI agent should implement this",
        }
        return descriptions[self]


@dataclass
class ClarificationQuestion:
    """A single clarifying question with its dimension and priority."""
    
    question: str
    dimension: ClarificationDimension
    priority: int  # 1 = highest priority
    answered: bool = False
    answer: Optional[str] = None
    
    def to_dict(self) -> dict:
        """Convert the clarification question to a dictionary.

        Returns:
            dict: Dictionary representation with question, dimension name,
                priority, answered status, and answer.
        """
        return {
            "question": self.question,
            "dimension": self.dimension.name,
            "priority": self.priority,
            "answered": self.answered,
            "answer": self.answer,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "ClarificationQuestion":
        """Create a ClarificationQuestion instance from a dictionary.

        Args:
            data: Dictionary containing question, dimension, priority,
                answered, and optionally answer fields.

        Returns:
            ClarificationQuestion: A new instance populated from the dictionary.
        """
        return cls(
            question=data["question"],
            dimension=ClarificationDimension[data["dimension"]],
            priority=data["priority"],
            answered=data["answered"],
            answer=data.get("answer"),
        )


@dataclass
class ConversationMessage:
    """A single message in the conversation history."""
    
    role: str  # "user", "assistant", "system"
    content: str
    timestamp: datetime = field(default_factory=datetime.utcnow)
    state_at_time: Optional[str] = None
    
    def to_dict(self) -> dict:
        """Convert the conversation message to a dictionary.

        Returns:
            dict: Dictionary representation with role, content,
                ISO-formatted timestamp, and state_at_time.
        """
        return {
            "role": self.role,
            "content": self.content,
            "timestamp": self.timestamp.isoformat(),
            "state_at_time": self.state_at_time,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "ConversationMessage":
        """Create a ConversationMessage instance from a dictionary.

        Args:
            data: Dictionary containing role, content, timestamp (ISO format),
                and optionally state_at_time fields.

        Returns:
            ConversationMessage: A new instance populated from the dictionary.
        """
        return cls(
            role=data["role"],
            content=data["content"],
            timestamp=datetime.fromisoformat(data["timestamp"]),
            state_at_time=data.get("state_at_time"),
        )


@dataclass
class PolishedPrompt:
    """The final polished prompt output."""
    
    role: str
    objective: str
    non_goals: list[str]
    functional_requirements: list[str]
    technical_requirements: list[str]
    architecture_guidelines: list[str]
    data_models: list[str]
    edge_cases: list[str]
    testing_requirements: list[str]
    delivery_format: str
    
    def to_markdown(self) -> str:
        """Render the prompt as a markdown document.

        Returns:
            str: A formatted markdown string with all prompt sections
                including role, objective, requirements, and guidelines.
        """
        sections = []
        
        sections.append("# ROLE")
        sections.append(self.role)
        sections.append("")
        
        sections.append("# OBJECTIVE")
        sections.append(self.objective)
        sections.append("")
        
        sections.append("# NON-GOALS")
        for item in self.non_goals:
            sections.append(f"- {item}")
        sections.append("")
        
        sections.append("# FUNCTIONAL REQUIREMENTS")
        for i, item in enumerate(self.functional_requirements, 1):
            sections.append(f"{i}. {item}")
        sections.append("")
        
        sections.append("# TECHNICAL REQUIREMENTS")
        for i, item in enumerate(self.technical_requirements, 1):
            sections.append(f"{i}. {item}")
        sections.append("")
        
        sections.append("# ARCHITECTURE GUIDELINES")
        for item in self.architecture_guidelines:
            sections.append(f"- {item}")
        sections.append("")
        
        sections.append("# DATA MODELS")
        for item in self.data_models:
            sections.append(f"- {item}")
        sections.append("")
        
        sections.append("# EDGE CASES & FAILURE MODES")
        for item in self.edge_cases:
            sections.append(f"- {item}")
        sections.append("")
        
        sections.append("# TESTING REQUIREMENTS")
        for item in self.testing_requirements:
            sections.append(f"- {item}")
        sections.append("")
        
        sections.append("# DELIVERY FORMAT")
        sections.append(self.delivery_format)
        
        return "\n".join(sections)
    
    def to_dict(self) -> dict:
        """Convert the polished prompt to a dictionary.

        Returns:
            dict: Dictionary representation containing all prompt fields
                including role, objective, requirements, and guidelines.
        """
        return {
            "role": self.role,
            "objective": self.objective,
            "non_goals": self.non_goals,
            "functional_requirements": self.functional_requirements,
            "technical_requirements": self.technical_requirements,
            "architecture_guidelines": self.architecture_guidelines,
            "data_models": self.data_models,
            "edge_cases": self.edge_cases,
            "testing_requirements": self.testing_requirements,
            "delivery_format": self.delivery_format,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "PolishedPrompt":
        """Create a PolishedPrompt instance from a dictionary.

        Args:
            data: Dictionary containing all prompt fields (role, objective,
                non_goals, requirements, guidelines, etc.).

        Returns:
            PolishedPrompt: A new instance populated from the dictionary.
        """
        return cls(**data)


@dataclass
class Session:
    """A complete polishing session with all state and history."""
    
    session_id: str
    thread_id: str
    user_id: str
    guild_id: str
    initial_idea: str
    state_machine_data: dict
    conversation_history: list[ConversationMessage] = field(default_factory=list)
    clarification_questions: list[ClarificationQuestion] = field(default_factory=list)
    scope_summary: Optional[str] = None
    scope_confirmed: bool = False
    polished_prompt: Optional[PolishedPrompt] = None
    created_at: datetime = field(default_factory=datetime.utcnow)
    updated_at: datetime = field(default_factory=datetime.utcnow)
    clarification_loop_count: int = 0
    max_clarification_loops: int = 10
    
    def add_message(self, role: str, content: str, state: str) -> None:
        """Add a message to the conversation history.

        Args:
            role: The role of the message sender ("user", "assistant", or "system").
            content: The text content of the message.
            state: The state machine state at the time of the message.
        """
        self.conversation_history.append(
            ConversationMessage(
                role=role,
                content=content,
                state_at_time=state,
            )
        )
        self.updated_at = datetime.utcnow()
    
    def get_unanswered_questions(self) -> list[ClarificationQuestion]:
        """Get all unanswered clarification questions.

        Returns:
            list[ClarificationQuestion]: List of questions that have not
                been answered yet.
        """
        return [q for q in self.clarification_questions if not q.answered]
    
    def has_exceeded_loop_limit(self) -> bool:
        """Check if clarification loop limit has been exceeded.

        Returns:
            bool: True if the current loop count has reached or exceeded
                the maximum allowed loops, False otherwise.
        """
        return self.clarification_loop_count >= self.max_clarification_loops
    
    def to_dict(self) -> dict:
        """Convert the session to a dictionary for serialization.

        Returns:
            dict: Dictionary representation containing all session data
                including IDs, state, conversation history, and timestamps.
        """
        return {
            "session_id": self.session_id,
            "thread_id": self.thread_id,
            "user_id": self.user_id,
            "guild_id": self.guild_id,
            "initial_idea": self.initial_idea,
            "state_machine_data": self.state_machine_data,
            "conversation_history": [m.to_dict() for m in self.conversation_history],
            "clarification_questions": [q.to_dict() for q in self.clarification_questions],
            "scope_summary": self.scope_summary,
            "scope_confirmed": self.scope_confirmed,
            "polished_prompt": self.polished_prompt.to_dict() if self.polished_prompt else None,
            "created_at": self.created_at.isoformat(),
            "updated_at": self.updated_at.isoformat(),
            "clarification_loop_count": self.clarification_loop_count,
            "max_clarification_loops": self.max_clarification_loops,
        }
    
    @classmethod
    def from_dict(cls, data: dict) -> "Session":
        """Create a Session instance from a dictionary.

        Args:
            data: Dictionary containing all session fields including IDs,
                initial_idea, state_machine_data, conversation_history,
                clarification_questions, and timestamps.

        Returns:
            Session: A new instance populated from the dictionary.
        """
        return cls(
            session_id=data["session_id"],
            thread_id=data["thread_id"],
            user_id=data["user_id"],
            guild_id=data["guild_id"],
            initial_idea=data["initial_idea"],
            state_machine_data=data["state_machine_data"],
            conversation_history=[
                ConversationMessage.from_dict(m) 
                for m in data.get("conversation_history", [])
            ],
            clarification_questions=[
                ClarificationQuestion.from_dict(q) 
                for q in data.get("clarification_questions", [])
            ],
            scope_summary=data.get("scope_summary"),
            scope_confirmed=data.get("scope_confirmed", False),
            polished_prompt=PolishedPrompt.from_dict(data["polished_prompt"]) 
                if data.get("polished_prompt") else None,
            created_at=datetime.fromisoformat(data["created_at"]),
            updated_at=datetime.fromisoformat(data["updated_at"]),
            clarification_loop_count=data.get("clarification_loop_count", 0),
            max_clarification_loops=data.get("max_clarification_loops", 10),
        )
