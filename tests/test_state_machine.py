"""Tests for the state machine implementation."""

import pytest
from prompt_therapy.core.state_machine import (
    State,
    StateMachine,
    StateTransitionError,
)


class TestStateMachine:
    """Tests for StateMachine class."""
    
    def test_initial_state(self):
        """Test that state machine starts in INIT state.

        Verifies the default initialization behavior of StateMachine
        creates an instance in the INIT state.
        """
        sm = StateMachine()
        assert sm.state == State.INIT
    
    def test_custom_initial_state(self):
        """Test creating state machine with custom initial state.

        Verifies that StateMachine can be initialized with a non-default
        starting state.
        """
        sm = StateMachine(State.CLARIFICATION)
        assert sm.state == State.CLARIFICATION
    
    def test_valid_transition_init_to_intake(self):
        """Test valid transition from INIT to INTAKE.

        Verifies that the transition method returns the new state and
        updates the internal state correctly.
        """
        sm = StateMachine()
        result = sm.transition(State.INTAKE)
        assert result == State.INTAKE
        assert sm.state == State.INTAKE
    
    def test_valid_transition_intake_to_clarification(self):
        """Test valid transition from INTAKE to CLARIFICATION.

        Verifies that INTAKE state can transition to CLARIFICATION state
        as per the allowed transitions.
        """
        sm = StateMachine(State.INTAKE)
        result = sm.transition(State.CLARIFICATION)
        assert result == State.CLARIFICATION
    
    def test_clarification_can_loop(self):
        """Test that CLARIFICATION can transition to itself.

        Verifies that the CLARIFICATION state supports self-loops for
        iterative clarification rounds.
        """
        sm = StateMachine(State.CLARIFICATION)
        result = sm.transition(State.CLARIFICATION)
        assert result == State.CLARIFICATION
    
    def test_invalid_transition_raises_error(self):
        """Test that invalid transitions raise StateTransitionError.

        Verifies that attempting an invalid state transition raises
        StateTransitionError with correct current and target state info.

        Raises:
            StateTransitionError: When transition from INIT to FINAL_OUTPUT
                is attempted.
        """
        sm = StateMachine()
        with pytest.raises(StateTransitionError) as exc_info:
            sm.transition(State.FINAL_OUTPUT)
        
        assert exc_info.value.current_state == State.INIT
        assert exc_info.value.target_state == State.FINAL_OUTPUT
    
    def test_scope_freeze_requires_confirmation(self):
        """Test that SCOPE_FREEZE to COMPILATION requires confirmation.

        Verifies that transitioning from SCOPE_FREEZE to COMPILATION
        without explicit confirmation raises a ValueError.

        Raises:
            ValueError: When confirmation is not provided for the transition.
        """
        sm = StateMachine(State.SCOPE_FREEZE)
        
        with pytest.raises(ValueError, match="requires user confirmation"):
            sm.transition(State.COMPILATION)
    
    def test_scope_freeze_with_confirmation(self):
        """Test SCOPE_FREEZE to COMPILATION with confirmation.

        Verifies that transitioning from SCOPE_FREEZE to COMPILATION
        succeeds when the confirmed flag is set to True.
        """
        sm = StateMachine(State.SCOPE_FREEZE)
        result = sm.transition(State.COMPILATION, confirmed=True)
        assert result == State.COMPILATION
    
    def test_transition_history(self):
        """Test that transitions are recorded in history.

        Verifies that each state transition is appended to the history
        as a tuple of (from_state, to_state).
        """
        sm = StateMachine()
        sm.transition(State.INTAKE)
        sm.transition(State.CLARIFICATION)
        
        history = sm.history
        assert len(history) == 2
        assert history[0] == (State.INIT, State.INTAKE)
        assert history[1] == (State.INTAKE, State.CLARIFICATION)
    
    def test_can_transition_check(self):
        """Test can_transition predicate.

        Verifies that can_transition correctly reports whether a
        transition to a given state is allowed from the current state.
        """
        sm = StateMachine()
        
        assert sm.can_transition(State.INTAKE) is True
        assert sm.can_transition(State.FINAL_OUTPUT) is False
    
    def test_is_terminal(self):
        """Test is_terminal check.

        Verifies that is_terminal correctly identifies terminal states
        (COMPLETED, ABANDONED) vs non-terminal states.
        """
        sm = StateMachine()
        assert sm.is_terminal() is False
        
        sm = StateMachine(State.COMPLETED)
        assert sm.is_terminal() is True
        
        sm = StateMachine(State.ABANDONED)
        assert sm.is_terminal() is True
    
    def test_is_user_facing(self):
        """Test is_user_facing check.

        Verifies that is_user_facing correctly distinguishes between
        states that require user interaction (INTAKE, CLARIFICATION,
        SCOPE_FREEZE, FINAL_OUTPUT) and internal processing states.
        """
        # User-facing states
        assert StateMachine(State.INTAKE).is_user_facing() is True
        assert StateMachine(State.CLARIFICATION).is_user_facing() is True
        assert StateMachine(State.SCOPE_FREEZE).is_user_facing() is True
        assert StateMachine(State.FINAL_OUTPUT).is_user_facing() is True
        
        # Internal states
        assert StateMachine(State.INIT).is_user_facing() is False
        assert StateMachine(State.COMPILATION).is_user_facing() is False
        assert StateMachine(State.QUALITY_GATE).is_user_facing() is False
    
    def test_allowed_outputs(self):
        """Test get_allowed_outputs for different states.

        Verifies that each state returns the correct set of allowed
        output types, and that internal states return an empty list.
        """
        assert "acknowledgment" in StateMachine(State.INTAKE).get_allowed_outputs()
        assert "clarifying_questions" in StateMachine(State.CLARIFICATION).get_allowed_outputs()
        assert "scope_summary" in StateMachine(State.SCOPE_FREEZE).get_allowed_outputs()
        assert "polished_prompt" in StateMachine(State.FINAL_OUTPUT).get_allowed_outputs()
        assert StateMachine(State.COMPILATION).get_allowed_outputs() == []
    
    def test_serialize_deserialize(self):
        """Test serialization and deserialization.

        Verifies that a StateMachine can be serialized to a data format
        and restored with the same state and transition history.
        """
        sm = StateMachine()
        sm.transition(State.INTAKE)
        sm.transition(State.CLARIFICATION)
        
        data = sm.serialize()
        restored = StateMachine.deserialize(data)
        
        assert restored.state == State.CLARIFICATION
        assert len(restored.history) == 2
    
    def test_any_state_can_abandon(self):
        """Test that any active state can transition to ABANDONED.

        Verifies that all non-terminal states support transitioning to
        the ABANDONED state, allowing users to exit at any point.
        """
        for state in [State.INIT, State.INTAKE, State.CLARIFICATION, 
                      State.SCOPE_FREEZE, State.COMPILATION, State.QUALITY_GATE]:
            sm = StateMachine(state)
            assert sm.can_transition(State.ABANDONED) is True


class TestStateTransitionError:
    """Tests for StateTransitionError exception."""
    
    def test_error_message(self):
        """Test error message formatting.

        Verifies that the error message includes both the current state
        and target state names for debugging purposes.
        """
        error = StateTransitionError(State.INIT, State.FINAL_OUTPUT)
        assert "INIT" in str(error)
        assert "FINAL_OUTPUT" in str(error)
    
    def test_error_attributes(self):
        """Test error attributes.

        Verifies that StateTransitionError stores the current_state and
        target_state as accessible attributes.
        """
        error = StateTransitionError(State.INTAKE, State.COMPLETED)
        assert error.current_state == State.INTAKE
        assert error.target_state == State.COMPLETED
