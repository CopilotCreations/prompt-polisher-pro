"""Tests for core models."""

import pytest
from datetime import datetime
from prompt_polisher.core.models import (
    Session,
    ClarificationQuestion,
    ClarificationDimension,
    ConversationMessage,
    PolishedPrompt,
)


class TestClarificationQuestion:
    """Tests for ClarificationQuestion model."""
    
    def test_create_question(self):
        """Test creating a clarification question."""
        q = ClarificationQuestion(
            question="What language should this be written in?",
            dimension=ClarificationDimension.TECHNICAL_CONSTRAINTS,
            priority=1,
        )
        
        assert q.question == "What language should this be written in?"
        assert q.dimension == ClarificationDimension.TECHNICAL_CONSTRAINTS
        assert q.priority == 1
        assert q.answered is False
        assert q.answer is None
    
    def test_question_serialization(self):
        """Test question to_dict and from_dict."""
        q = ClarificationQuestion(
            question="What is the target audience?",
            dimension=ClarificationDimension.PROBLEM_DEFINITION,
            priority=2,
            answered=True,
            answer="Developers",
        )
        
        data = q.to_dict()
        restored = ClarificationQuestion.from_dict(data)
        
        assert restored.question == q.question
        assert restored.dimension == q.dimension
        assert restored.priority == q.priority
        assert restored.answered == q.answered
        assert restored.answer == q.answer


class TestConversationMessage:
    """Tests for ConversationMessage model."""
    
    def test_create_message(self):
        """Test creating a conversation message."""
        msg = ConversationMessage(
            role="user",
            content="I want to build a CLI tool",
        )
        
        assert msg.role == "user"
        assert msg.content == "I want to build a CLI tool"
        assert isinstance(msg.timestamp, datetime)
    
    def test_message_with_state(self):
        """Test message with state tracking."""
        msg = ConversationMessage(
            role="assistant",
            content="Let me ask some questions",
            state_at_time="CLARIFICATION",
        )
        
        assert msg.state_at_time == "CLARIFICATION"
    
    def test_message_serialization(self):
        """Test message to_dict and from_dict."""
        msg = ConversationMessage(
            role="user",
            content="Test content",
            state_at_time="INTAKE",
        )
        
        data = msg.to_dict()
        restored = ConversationMessage.from_dict(data)
        
        assert restored.role == msg.role
        assert restored.content == msg.content
        assert restored.state_at_time == msg.state_at_time


class TestPolishedPrompt:
    """Tests for PolishedPrompt model."""
    
    @pytest.fixture
    def sample_prompt(self):
        """Create a sample polished prompt."""
        return PolishedPrompt(
            role="You are a Python developer creating a CLI tool",
            objective="Build a dotfiles manager with sync capabilities",
            non_goals=["GUI interface", "Windows support"],
            functional_requirements=[
                "Detect dotfiles in home directory",
                "Sync to Git repository",
                "Support multiple machines",
            ],
            technical_requirements=[
                "Python 3.11+",
                "Use pathlib for file operations",
            ],
            architecture_guidelines=[
                "Use click for CLI",
                "Modular design with plugins",
            ],
            data_models=[
                "DotfileConfig: path, repo, branch",
                "Machine: hostname, os, dotfiles",
            ],
            edge_cases=[
                "Handle missing home directory",
                "Handle Git conflicts",
            ],
            testing_requirements=[
                "Unit tests with pytest",
                "Integration tests for Git operations",
            ],
            delivery_format="Single Python package with CLI entry point",
        )
    
    def test_to_markdown(self, sample_prompt):
        """Test markdown generation."""
        md = sample_prompt.to_markdown()
        
        assert "# ROLE" in md
        assert "# OBJECTIVE" in md
        assert "# NON-GOALS" in md
        assert "# FUNCTIONAL REQUIREMENTS" in md
        assert "# TECHNICAL REQUIREMENTS" in md
        assert "# ARCHITECTURE GUIDELINES" in md
        assert "# DATA MODELS" in md
        assert "# EDGE CASES & FAILURE MODES" in md
        assert "# TESTING REQUIREMENTS" in md
        assert "# DELIVERY FORMAT" in md
        
        assert "Python developer" in md
        assert "dotfiles manager" in md
        assert "GUI interface" in md
    
    def test_serialization(self, sample_prompt):
        """Test prompt to_dict and from_dict."""
        data = sample_prompt.to_dict()
        restored = PolishedPrompt.from_dict(data)
        
        assert restored.role == sample_prompt.role
        assert restored.objective == sample_prompt.objective
        assert restored.non_goals == sample_prompt.non_goals
        assert restored.functional_requirements == sample_prompt.functional_requirements


class TestSession:
    """Tests for Session model."""
    
    @pytest.fixture
    def sample_session(self):
        """Create a sample session."""
        return Session(
            session_id="test-123",
            thread_id="thread-456",
            user_id="user-789",
            guild_id="guild-101",
            initial_idea="Build a CLI tool",
            state_machine_data={"state": "INIT", "history": []},
        )
    
    def test_add_message(self, sample_session):
        """Test adding messages to session."""
        sample_session.add_message("user", "Hello", "INIT")
        
        assert len(sample_session.conversation_history) == 1
        assert sample_session.conversation_history[0].role == "user"
        assert sample_session.conversation_history[0].content == "Hello"
    
    def test_get_unanswered_questions(self, sample_session):
        """Test getting unanswered questions."""
        sample_session.clarification_questions = [
            ClarificationQuestion(
                question="Q1?",
                dimension=ClarificationDimension.PROBLEM_DEFINITION,
                priority=1,
                answered=True,
            ),
            ClarificationQuestion(
                question="Q2?",
                dimension=ClarificationDimension.FUNCTIONAL_SCOPE,
                priority=2,
                answered=False,
            ),
        ]
        
        unanswered = sample_session.get_unanswered_questions()
        assert len(unanswered) == 1
        assert unanswered[0].question == "Q2?"
    
    def test_has_exceeded_loop_limit(self, sample_session):
        """Test loop limit checking."""
        sample_session.max_clarification_loops = 5
        sample_session.clarification_loop_count = 4
        assert sample_session.has_exceeded_loop_limit() is False
        
        sample_session.clarification_loop_count = 5
        assert sample_session.has_exceeded_loop_limit() is True
    
    def test_serialization(self, sample_session):
        """Test session to_dict and from_dict."""
        sample_session.add_message("user", "Test", "INIT")
        
        data = sample_session.to_dict()
        restored = Session.from_dict(data)
        
        assert restored.session_id == sample_session.session_id
        assert restored.thread_id == sample_session.thread_id
        assert restored.initial_idea == sample_session.initial_idea
        assert len(restored.conversation_history) == 1


class TestClarificationDimension:
    """Tests for ClarificationDimension enum."""
    
    def test_all_dimensions_have_descriptions(self):
        """Test that all dimensions have descriptions."""
        for dimension in ClarificationDimension:
            assert dimension.description is not None
            assert len(dimension.description) > 0
    
    def test_dimension_descriptions(self):
        """Test specific dimension descriptions."""
        assert "problem" in ClarificationDimension.PROBLEM_DEFINITION.description.lower()
        assert "feature" in ClarificationDimension.FUNCTIONAL_SCOPE.description.lower() or \
               "capabilit" in ClarificationDimension.FUNCTIONAL_SCOPE.description.lower()
