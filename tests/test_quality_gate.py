"""Tests for the quality gate."""

import pytest
from prompt_therapy.core.quality_gate import QualityGate, QualityGateResult
from prompt_therapy.core.models import Session, PolishedPrompt


class TestQualityGate:
    """Tests for QualityGate class."""
    
    @pytest.fixture
    def sample_session(self):
        """Create a sample session for testing.

        Returns:
            Session: A session object with test data for quality gate testing.
        """
        return Session(
            session_id="test-123",
            thread_id="thread-456",
            user_id="user-789",
            guild_id="guild-101",
            initial_idea="Build a CLI tool",
            state_machine_data={"state": "QUALITY_GATE", "history": []},
        )
    
    @pytest.fixture
    def complete_prompt(self):
        """Create a complete, valid prompt with all required fields populated.

        Returns:
            PolishedPrompt: A fully populated prompt that should pass all quality checks.
        """
        return PolishedPrompt(
            role="You are an experienced Python developer building CLI applications",
            objective="Create a dotfiles management tool that syncs configuration files across machines",
            non_goals=["GUI interface is not required"],
            functional_requirements=[
                "Detect dotfiles in the user home directory",
                "Create symlinks to a central repository",
                "Push and pull changes to a Git remote",
            ],
            technical_requirements=[
                "Python 3.11 or higher",
                "Use click library for CLI interface",
            ],
            architecture_guidelines=[
                "Follow single-responsibility principle",
                "Use pathlib for all file operations",
            ],
            data_models=[
                "DotfileEntry: source_path, target_path, is_active",
            ],
            edge_cases=[
                "Handle case when dotfile already exists and is not a symlink",
                "Handle case when Git repository is not initialized",
            ],
            testing_requirements=[
                "Write unit tests using pytest",
            ],
            delivery_format="A Python package installable via pip with a single CLI entry point",
        )
    
    @pytest.fixture
    def incomplete_prompt(self):
        """Create an incomplete prompt missing required fields.

        Returns:
            PolishedPrompt: A prompt with empty or insufficient fields that should
                fail quality checks.
        """
        return PolishedPrompt(
            role="",  # Empty
            objective="Do something",  # Too short
            non_goals=[],  # Empty
            functional_requirements=["One"],  # Less than 3
            technical_requirements=[],  # Empty
            architecture_guidelines=[],
            data_models=[],
            edge_cases=[],
            testing_requirements=[],
            delivery_format="",  # Empty
        )
    
    def test_complete_prompt_passes(self, sample_session, complete_prompt):
        """Test that a complete prompt passes the quality gate.

        Args:
            sample_session: Pytest fixture providing a test session.
            complete_prompt: Pytest fixture providing a fully populated prompt.
        """
        gate = QualityGate(sample_session)
        result = gate.run_checks(complete_prompt)
        
        assert result.passed is True
        assert len(result.errors) == 0
    
    def test_incomplete_prompt_fails(self, sample_session, incomplete_prompt):
        """Test that an incomplete prompt fails the quality gate.

        Args:
            sample_session: Pytest fixture providing a test session.
            incomplete_prompt: Pytest fixture providing a prompt with missing fields.
        """
        gate = QualityGate(sample_session)
        result = gate.run_checks(incomplete_prompt)
        
        assert result.passed is False
        assert len(result.errors) > 0
    
    def test_role_check(self, sample_session, complete_prompt):
        """Test role validation for empty and non-empty values.

        Args:
            sample_session: Pytest fixture providing a test session.
            complete_prompt: Pytest fixture providing a fully populated prompt.
        """
        gate = QualityGate(sample_session)
        
        # Valid role
        check = gate._check_role(complete_prompt)
        assert check.passed is True
        
        # Invalid role
        complete_prompt.role = ""
        check = gate._check_role(complete_prompt)
        assert check.passed is False
    
    def test_functional_requirements_minimum(self, sample_session, complete_prompt):
        """Test that at least 3 functional requirements are required.

        Args:
            sample_session: Pytest fixture providing a test session.
            complete_prompt: Pytest fixture providing a fully populated prompt.
        """
        gate = QualityGate(sample_session)
        
        # Valid - 3 requirements
        check = gate._check_functional_requirements(complete_prompt)
        assert check.passed is True
        
        # Invalid - less than 3
        complete_prompt.functional_requirements = ["Only one"]
        check = gate._check_functional_requirements(complete_prompt)
        assert check.passed is False
    
    def test_ambiguity_detection(self, sample_session, complete_prompt):
        """Test detection of ambiguous language in prompts.

        Args:
            sample_session: Pytest fixture providing a test session.
            complete_prompt: Pytest fixture providing a fully populated prompt.
        """
        gate = QualityGate(sample_session)
        
        # No ambiguity
        check = gate._check_ambiguity(complete_prompt)
        assert check.passed is True
        
        # Add ambiguous language
        complete_prompt.objective = "The tool should maybe do something"
        check = gate._check_ambiguity(complete_prompt)
        assert check.passed is False
        assert "maybe" in check.message or "should" in check.message
    
    def test_revision_hints_generated(self, sample_session, incomplete_prompt):
        """Test that revision hints are generated for quality check failures.

        Args:
            sample_session: Pytest fixture providing a test session.
            incomplete_prompt: Pytest fixture providing a prompt with missing fields.
        """
        gate = QualityGate(sample_session)
        result = gate.run_checks(incomplete_prompt)
        
        assert len(result.revision_hints) > 0


class TestQualityGateResult:
    """Tests for QualityGateResult dataclass."""
    
    def test_errors_property(self):
        """Test that errors property filters only error-level check results.

        Verifies that the errors property returns only checks with severity
        'error', excluding 'info' and 'warning' levels.
        """
        from prompt_therapy.core.quality_gate import QualityCheckResult
        
        checks = [
            QualityCheckResult("check1", True, "OK", "info"),
            QualityCheckResult("check2", False, "Failed", "error"),
            QualityCheckResult("check3", False, "Warning", "warning"),
        ]
        
        result = QualityGateResult(passed=False, checks=checks, revision_hints=[])
        
        assert len(result.errors) == 1
        assert result.errors[0].check_name == "check2"
    
    def test_warnings_property(self):
        """Test that warnings property filters only warning-level check results.

        Verifies that the warnings property returns only checks with severity
        'warning', excluding 'info' and 'error' levels.
        """
        from prompt_therapy.core.quality_gate import QualityCheckResult
        
        checks = [
            QualityCheckResult("check1", False, "Error", "error"),
            QualityCheckResult("check2", False, "Warning", "warning"),
        ]
        
        result = QualityGateResult(passed=False, checks=checks, revision_hints=[])
        
        assert len(result.warnings) == 1
        assert result.warnings[0].check_name == "check2"
