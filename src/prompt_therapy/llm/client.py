"""LLM client for GPT-5.2 interactions."""

import json
import logging
import re
from typing import Optional
from dataclasses import dataclass
from openai import AsyncOpenAI

from .prompts import SystemPrompts
from ..core.models import (
    Session,
    PolishedPrompt,
    ClarificationQuestion,
    ClarificationDimension,
)
from ..core.state_machine import State

logger = logging.getLogger(__name__)


@dataclass
class LLMResponse:
    """Response from the LLM."""
    
    content: str
    ready_for_next_state: bool = False
    parsed_prompt: Optional[PolishedPrompt] = None
    generated_questions: list[ClarificationQuestion] = None
    
    def __post_init__(self):
        if self.generated_questions is None:
            self.generated_questions = []


class LLMClient:
    """Client for interacting with GPT-5.2.
    
    Handles all LLM calls with appropriate system prompts
    and response parsing for each state.
    """
    
    MODEL = "gpt-5.2"
    MAX_TOKENS = 4096
    TEMPERATURE_BY_STATE = {
        State.INTAKE: 0.3,
        State.CLARIFICATION: 0.4,
        State.SCOPE_FREEZE: 0.3,
        State.COMPILATION: 0.2,  # Lower temp for more consistent output
        State.QUALITY_GATE: 0.2,
    }
    
    def __init__(self, api_key: str, base_url: Optional[str] = None):
        """Initialize the LLM client.

        Args:
            api_key: OpenAI API key for authentication.
            base_url: Optional custom base URL for the API endpoint.
        """
        self.client = AsyncOpenAI(
            api_key=api_key,
            base_url=base_url,
        )
    
    async def process_intake(self, session: Session) -> LLMResponse:
        """Process the INTAKE state by acknowledging and explaining the process.

        Args:
            session: The current session containing the user's initial idea.

        Returns:
            LLMResponse with acknowledgment content and ready_for_next_state=True.
        """
        messages = [
            {"role": "system", "content": SystemPrompts.INTAKE},
            {"role": "user", "content": f"My project idea:\n\n{session.initial_idea}"},
        ]
        
        response = await self._call_llm(messages, State.INTAKE)
        return LLMResponse(content=response, ready_for_next_state=True)
    
    async def generate_clarification_questions(
        self,
        session: Session,
        previous_answers: Optional[str] = None,
    ) -> LLMResponse:
        """Generate clarifying questions based on session context.

        Builds context from the session history and generates targeted questions
        to gather more information about the user's project idea.

        Args:
            session: The current session with initial idea and any previous Q&A.
            previous_answers: Optional latest user response to incorporate.

        Returns:
            LLMResponse containing questions or ready_for_next_state if sufficient
            information has been gathered.
        """
        # Build context from session history
        context_parts = [f"Initial idea:\n{session.initial_idea}"]
        
        # Add previous Q&A if available
        if session.clarification_questions:
            qa_text = []
            for q in session.clarification_questions:
                if q.answered and q.answer:
                    qa_text.append(f"Q: {q.question}\nA: {q.answer}")
            if qa_text:
                context_parts.append("Previous Q&A:\n" + "\n\n".join(qa_text))
        
        # Add latest user response if provided
        if previous_answers:
            context_parts.append(f"Latest user response:\n{previous_answers}")
        
        context = "\n\n---\n\n".join(context_parts)
        
        # Choose prompt based on whether we have previous answers
        if previous_answers or session.clarification_questions:
            system_prompt = SystemPrompts.CLARIFICATION_WITH_CONTEXT
        else:
            system_prompt = SystemPrompts.CLARIFICATION
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": context},
        ]
        
        response = await self._call_llm(messages, State.CLARIFICATION)
        
        # Check if ready for scope freeze
        ready = "READY_FOR_SCOPE_FREEZE" in response
        
        # Parse questions from response
        questions = self._parse_questions(response) if not ready else []
        
        # Clean up the response for user display
        display_response = response.replace("READY_FOR_SCOPE_FREEZE", "").strip()
        if ready and not display_response:
            display_response = "I have enough information to proceed. Moving to scope confirmation."
        
        return LLMResponse(
            content=display_response,
            ready_for_next_state=ready,
            generated_questions=questions,
        )
    
    async def generate_scope_summary(self, session: Session) -> LLMResponse:
        """Generate a scope summary for user confirmation.

        Compiles all gathered information into a structured summary that the
        user can review and confirm before prompt compilation.

        Args:
            session: The current session with all clarifications and history.

        Returns:
            LLMResponse with the scope summary content.
        """
        # Build full context
        context_parts = [f"Initial idea:\n{session.initial_idea}"]
        
        # Add all Q&A
        if session.clarification_questions:
            qa_text = []
            for q in session.clarification_questions:
                if q.answered and q.answer:
                    qa_text.append(f"Q: {q.question}\nA: {q.answer}")
            if qa_text:
                context_parts.append("Clarifications:\n" + "\n\n".join(qa_text))
        
        # Add relevant conversation history
        for msg in session.conversation_history:
            if msg.role == "user" and msg.content != session.initial_idea:
                context_parts.append(f"User input:\n{msg.content}")
        
        context = "\n\n---\n\n".join(context_parts)
        
        messages = [
            {"role": "system", "content": SystemPrompts.SCOPE_FREEZE},
            {"role": "user", "content": context},
        ]
        
        response = await self._call_llm(messages, State.SCOPE_FREEZE)
        return LLMResponse(content=response, ready_for_next_state=False)
    
    async def compile_prompt(self, session: Session) -> LLMResponse:
        """Compile the final polished prompt from session data.

        Transforms all gathered requirements and clarifications into a
        comprehensive, structured prompt ready for use with coding agents.

        Args:
            session: The current session with confirmed scope and all context.

        Returns:
            LLMResponse with compiled prompt content and parsed_prompt structure.
        """
        # Build comprehensive context
        context_parts = [
            f"# Original Idea\n{session.initial_idea}",
            f"# Confirmed Scope\n{session.scope_summary}",
        ]
        
        # Add all clarifications
        if session.clarification_questions:
            qa_text = []
            for q in session.clarification_questions:
                if q.answered and q.answer:
                    qa_text.append(f"- {q.question}\n  Answer: {q.answer}")
            if qa_text:
                context_parts.append("# All Clarifications\n" + "\n".join(qa_text))
        
        context = "\n\n".join(context_parts)
        
        messages = [
            {"role": "system", "content": SystemPrompts.COMPILATION},
            {"role": "user", "content": context},
        ]
        
        response = await self._call_llm(messages, State.COMPILATION)
        
        # Parse the response into structured prompt
        parsed = self._parse_polished_prompt(response)
        
        return LLMResponse(
            content=response,
            ready_for_next_state=True,
            parsed_prompt=parsed,
        )
    
    async def revise_prompt(
        self,
        session: Session,
        current_prompt: str,
        revision_hints: list[str],
    ) -> LLMResponse:
        """Revise a prompt based on quality gate feedback.

        Takes feedback from the quality gate and applies targeted improvements
        to the compiled prompt.

        Args:
            session: The current session context.
            current_prompt: The prompt text to be revised.
            revision_hints: List of specific improvements to apply.

        Returns:
            LLMResponse with revised prompt content and updated parsed_prompt.
        """
        hints_text = "\n".join(f"- {h}" for h in revision_hints)
        system_prompt = SystemPrompts.QUALITY_GATE_REVISION.replace(
            "{{revision_hints}}", hints_text
        )
        
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": f"Current prompt to revise:\n\n{current_prompt}"},
        ]
        
        response = await self._call_llm(messages, State.QUALITY_GATE)
        parsed = self._parse_polished_prompt(response)
        
        return LLMResponse(
            content=response,
            ready_for_next_state=True,
            parsed_prompt=parsed,
        )
    
    async def check_safety(self, idea: str) -> tuple[bool, str]:
        """Check if a project idea is safe to proceed with.

        Evaluates the user's idea against safety guidelines to ensure it
        doesn't involve harmful or prohibited content.

        Args:
            idea: The project idea text to evaluate.

        Returns:
            A tuple of (is_safe, reason) where is_safe is True if the idea
            passes safety checks, and reason contains an explanation if unsafe.
        """
        messages = [
            {"role": "system", "content": SystemPrompts.SAFETY_CHECK},
            {"role": "user", "content": idea},
        ]
        
        response = await self._call_llm(messages, State.INIT, max_tokens=100)
        
        if response.strip().upper() == "SAFE":
            return True, ""
        elif response.strip().upper().startswith("UNSAFE:"):
            reason = response.split(":", 1)[1].strip()
            return False, reason
        else:
            # Default to safe if unclear (permissive)
            logger.warning(f"Unclear safety check response: {response}")
            return True, ""
    
    async def _call_llm(
        self,
        messages: list[dict],
        state: State,
        max_tokens: Optional[int] = None,
    ) -> str:
        """Make an LLM API call with state-appropriate parameters.

        Args:
            messages: List of message dicts with 'role' and 'content' keys.
            state: Current state to determine temperature setting.
            max_tokens: Optional override for maximum response tokens.

        Returns:
            The content string from the LLM response.

        Raises:
            Exception: If the API call fails.
        """
        temperature = self.TEMPERATURE_BY_STATE.get(state, 0.3)
        
        try:
            response = await self.client.chat.completions.create(
                model=self.MODEL,
                messages=messages,
                max_tokens=max_tokens or self.MAX_TOKENS,
                temperature=temperature,
            )
            return response.choices[0].message.content
        except Exception as e:
            logger.error(f"LLM call failed: {e}")
            raise
    
    def _parse_questions(self, response: str) -> list[ClarificationQuestion]:
        """Parse clarifying questions from LLM response text.

        Extracts numbered questions and associates them with their clarification
        dimension based on section headers in the response.

        Args:
            response: Raw LLM response text containing formatted questions.

        Returns:
            List of ClarificationQuestion objects parsed from the response.
        """
        questions = []
        current_dimension = ClarificationDimension.PROBLEM_DEFINITION
        priority = 1
        
        # Map dimension names to enum
        dimension_map = {
            "problem definition": ClarificationDimension.PROBLEM_DEFINITION,
            "functional scope": ClarificationDimension.FUNCTIONAL_SCOPE,
            "technical constraints": ClarificationDimension.TECHNICAL_CONSTRAINTS,
            "operational constraints": ClarificationDimension.OPERATIONAL_CONSTRAINTS,
            "agent execution": ClarificationDimension.AGENT_EXECUTION_REQUIREMENTS,
            "execution requirements": ClarificationDimension.AGENT_EXECUTION_REQUIREMENTS,
        }
        
        lines = response.split("\n")
        for line in lines:
            line = line.strip()
            
            # Check for dimension header
            for dim_name, dim_enum in dimension_map.items():
                if dim_name.lower() in line.lower() and "**" in line:
                    current_dimension = dim_enum
                    break
            
            # Check for numbered question
            match = re.match(r"^\d+[\.\)]\s*(.+\?)\s*$", line)
            if match:
                question_text = match.group(1)
                questions.append(ClarificationQuestion(
                    question=question_text,
                    dimension=current_dimension,
                    priority=priority,
                ))
                priority += 1
        
        return questions
    
    def _parse_polished_prompt(self, response: str) -> Optional[PolishedPrompt]:
        """Parse a polished prompt from LLM response text.

        Extracts structured sections from the formatted response and builds
        a PolishedPrompt object with all requirements and specifications.

        Args:
            response: Raw LLM response text with markdown section headers.

        Returns:
            PolishedPrompt object if parsing succeeds, None if parsing fails.
        """
        try:
            sections = {
                "role": "",
                "objective": "",
                "non_goals": [],
                "functional_requirements": [],
                "technical_requirements": [],
                "architecture_guidelines": [],
                "data_models": [],
                "edge_cases": [],
                "testing_requirements": [],
                "delivery_format": "",
            }
            
            current_section = None
            current_content = []
            
            # Section markers
            section_map = {
                "# role": "role",
                "# objective": "objective",
                "# non-goals": "non_goals",
                "# functional requirements": "functional_requirements",
                "# technical requirements": "technical_requirements",
                "# architecture guidelines": "architecture_guidelines",
                "# data models": "data_models",
                "# edge cases": "edge_cases",
                "# failure modes": "edge_cases",
                "# testing requirements": "testing_requirements",
                "# delivery format": "delivery_format",
            }
            
            lines = response.split("\n")
            for line in lines:
                line_lower = line.lower().strip()
                
                # Check for section header
                new_section = None
                for marker, section_name in section_map.items():
                    if line_lower.startswith(marker):
                        new_section = section_name
                        break
                
                if new_section:
                    # Save previous section
                    if current_section:
                        self._save_section(
                            sections, current_section, current_content
                        )
                    current_section = new_section
                    current_content = []
                elif current_section:
                    # Add to current section
                    if line.strip():
                        current_content.append(line.strip())
            
            # Save last section
            if current_section:
                self._save_section(sections, current_section, current_content)
            
            return PolishedPrompt(**sections)
            
        except Exception as e:
            logger.error(f"Failed to parse polished prompt: {e}")
            return None
    
    def _save_section(
        self,
        sections: dict,
        section_name: str,
        content: list[str],
    ) -> None:
        """Save parsed content to the appropriate section dictionary.

        Handles both list-type sections (requirements, edge cases, etc.) and
        string-type sections (role, objective) appropriately.

        Args:
            sections: Dictionary to update with parsed content.
            section_name: Key identifying which section to update.
            content: List of content lines to process and save.
        """
        if not content:
            return
        
        list_sections = {
            "non_goals", "functional_requirements", "technical_requirements",
            "architecture_guidelines", "data_models", "edge_cases",
            "testing_requirements"
        }
        
        if section_name in list_sections:
            # Parse as list, removing bullets and numbers
            items = []
            for line in content:
                # Remove bullet points and numbers
                cleaned = re.sub(r"^[\-\*\d+\.]+\s*", "", line)
                if cleaned:
                    items.append(cleaned)
            sections[section_name] = items
        else:
            # Join as single string
            sections[section_name] = " ".join(content)
