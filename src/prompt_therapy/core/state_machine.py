"""State machine implementation for Prompt Therapy.

The state machine enforces strict state transitions and ensures
the bot cannot skip states or produce output before scope is frozen.
"""

from enum import Enum, auto
from typing import Optional, Set
from dataclasses import dataclass


class State(Enum):
    """Explicit states for the polishing workflow."""
    
    INIT = auto()
    INTAKE = auto()
    CLARIFICATION = auto()
    SCOPE_FREEZE = auto()
    COMPILATION = auto()
    QUALITY_GATE = auto()
    FINAL_OUTPUT = auto()
    COMPLETED = auto()
    ABANDONED = auto()


class StateTransitionError(Exception):
    """Raised when an invalid state transition is attempted."""
    
    def __init__(self, current_state: State, target_state: State):
        """Initialize a state transition error.

        Args:
            current_state: The state the machine is currently in.
            target_state: The state that was attempted to transition to.
        """
        self.current_state = current_state
        self.target_state = target_state
        super().__init__(
            f"Invalid transition from {current_state.name} to {target_state.name}"
        )


@dataclass(frozen=True)
class TransitionRule:
    """Defines a valid state transition."""
    
    from_state: State
    to_state: State
    requires_confirmation: bool = False


class StateMachine:
    """Manages state transitions for a polishing session.
    
    The state machine enforces these invariants:
    1. States must be explicitly transitioned
    2. Only valid transitions are allowed
    3. Final output can only happen after QUALITY_GATE
    4. SCOPE_FREEZE requires explicit user confirmation
    """
    
    VALID_TRANSITIONS: Set[tuple[State, State]] = {
        (State.INIT, State.INTAKE),
        (State.INTAKE, State.CLARIFICATION),
        (State.CLARIFICATION, State.CLARIFICATION),  # Loop for more questions
        (State.CLARIFICATION, State.SCOPE_FREEZE),
        (State.SCOPE_FREEZE, State.CLARIFICATION),   # User requests changes
        (State.SCOPE_FREEZE, State.COMPILATION),
        (State.COMPILATION, State.QUALITY_GATE),
        (State.QUALITY_GATE, State.COMPILATION),     # Quality gate failed, revise
        (State.QUALITY_GATE, State.FINAL_OUTPUT),
        (State.FINAL_OUTPUT, State.COMPLETED),
        # Any state can transition to ABANDONED (timeout/error)
        (State.INIT, State.ABANDONED),
        (State.INTAKE, State.ABANDONED),
        (State.CLARIFICATION, State.ABANDONED),
        (State.SCOPE_FREEZE, State.ABANDONED),
        (State.COMPILATION, State.ABANDONED),
        (State.QUALITY_GATE, State.ABANDONED),
    }
    
    CONFIRMATION_REQUIRED: Set[tuple[State, State]] = {
        (State.SCOPE_FREEZE, State.COMPILATION),
    }
    
    def __init__(self, initial_state: State = State.INIT):
        """Initialize the state machine.

        Args:
            initial_state: The starting state. Defaults to State.INIT.
        """
        self._state = initial_state
        self._history: list[tuple[State, State]] = []
    
    @property
    def state(self) -> State:
        """Get the current state of the machine.

        Returns:
            The current State enum value.
        """
        return self._state
    
    @property
    def history(self) -> list[tuple[State, State]]:
        """Get the list of state transitions that have occurred.

        Returns:
            A copy of the transition history as a list of (from_state, to_state) tuples.
        """
        return self._history.copy()
    
    def can_transition(self, target: State) -> bool:
        """Check if transition to target state is valid.

        Args:
            target: The state to check transition validity for.

        Returns:
            True if the transition is allowed, False otherwise.
        """
        return (self._state, target) in self.VALID_TRANSITIONS
    
    def requires_confirmation(self, target: State) -> bool:
        """Check if transition to target requires user confirmation.

        Args:
            target: The state to check confirmation requirement for.

        Returns:
            True if user confirmation is required, False otherwise.
        """
        return (self._state, target) in self.CONFIRMATION_REQUIRED
    
    def transition(self, target: State, confirmed: bool = False) -> State:
        """Transition to a new state.
        
        Args:
            target: The state to transition to
            confirmed: Whether user confirmation was received
            
        Returns:
            The new state
            
        Raises:
            StateTransitionError: If the transition is invalid
            ValueError: If confirmation is required but not provided
        """
        if not self.can_transition(target):
            raise StateTransitionError(self._state, target)
        
        if self.requires_confirmation(target) and not confirmed:
            raise ValueError(
                f"Transition from {self._state.name} to {target.name} "
                "requires user confirmation"
            )
        
        previous = self._state
        self._state = target
        self._history.append((previous, target))
        return self._state
    
    def is_terminal(self) -> bool:
        """Check if the current state is terminal.

        Returns:
            True if the state is COMPLETED or ABANDONED, False otherwise.
        """
        return self._state in (State.COMPLETED, State.ABANDONED)
    
    def is_user_facing(self) -> bool:
        """Check if the current state produces user-visible output.

        Returns:
            True if the state allows user-facing output, False otherwise.
        """
        return self._state in (
            State.INTAKE,
            State.CLARIFICATION,
            State.SCOPE_FREEZE,
            State.FINAL_OUTPUT,
        )
    
    def get_allowed_outputs(self) -> list[str]:
        """Get the types of outputs allowed in the current state.

        Returns:
            A list of output type strings permitted in the current state.
        """
        output_map = {
            State.INIT: [],
            State.INTAKE: ["acknowledgment", "process_explanation"],
            State.CLARIFICATION: ["clarifying_questions"],
            State.SCOPE_FREEZE: ["scope_summary", "confirmation_request"],
            State.COMPILATION: [],  # Internal only
            State.QUALITY_GATE: [],  # Internal only
            State.FINAL_OUTPUT: ["polished_prompt"],
            State.COMPLETED: [],
            State.ABANDONED: ["timeout_message"],
        }
        return output_map.get(self._state, [])
    
    def serialize(self) -> dict:
        """Serialize state machine for persistence.

        Returns:
            A dictionary containing the current state name and transition history.
        """
        return {
            "state": self._state.name,
            "history": [(f.name, t.name) for f, t in self._history],
        }
    
    @classmethod
    def deserialize(cls, data: dict) -> "StateMachine":
        """Deserialize state machine from persistence.

        Args:
            data: A dictionary with 'state' and 'history' keys from serialize().

        Returns:
            A new StateMachine instance restored to the serialized state.
        """
        machine = cls(State[data["state"]])
        machine._history = [
            (State[f], State[t]) for f, t in data["history"]
        ]
        return machine
