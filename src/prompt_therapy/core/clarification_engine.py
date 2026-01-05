"""Clarification engine for generating and managing clarifying questions."""

from typing import Optional
from .models import (
    Session,
    ClarificationQuestion,
    ClarificationDimension,
    ConversationMessage,
)


class ClarificationEngine:
    """Engine for managing the clarification process.
    
    Responsibilities:
    - Determine which dimensions need clarification
    - Generate questions for each dimension
    - Track answered questions
    - Determine when clarification is complete
    """
    
    DIMENSION_PROBES = {
        ClarificationDimension.PROBLEM_DEFINITION: [
            "What specific problem is this solving?",
            "Who are the target users?",
            "What is the current pain point or workflow being addressed?",
            "What does success look like for this project?",
        ],
        ClarificationDimension.FUNCTIONAL_SCOPE: [
            "What are the core features that MUST be included?",
            "What features are explicitly OUT of scope?",
            "What are the expected user interactions?",
            "Are there any integrations with external systems?",
        ],
        ClarificationDimension.TECHNICAL_CONSTRAINTS: [
            "What programming language(s) should be used?",
            "Are there specific frameworks or libraries required?",
            "What are the platform or runtime requirements?",
            "Are there existing codebases this must integrate with?",
        ],
        ClarificationDimension.OPERATIONAL_CONSTRAINTS: [
            "What are the deployment requirements?",
            "Are there security or compliance requirements?",
            "What are the performance requirements?",
            "How should the system handle failures?",
        ],
        ClarificationDimension.AGENT_EXECUTION_REQUIREMENTS: [
            "Should the agent create a new project or modify existing code?",
            "What is the expected output format (files, structure)?",
            "Are there specific patterns or conventions to follow?",
            "Should tests be included in the implementation?",
        ],
    }
    
    def __init__(self, session: Session):
        """Initialize the clarification engine.

        Args:
            session: The session to manage clarification for.
        """
        self.session = session
    
    def get_missing_dimensions(self) -> list[ClarificationDimension]:
        """Identify dimensions that still need clarification.

        Analyzes answered questions and conversation history to determine
        which clarification dimensions have not been adequately addressed.

        Returns:
            A list of ClarificationDimension values that still need clarification.
        """
        answered_dimensions = set()
        
        for question in self.session.clarification_questions:
            if question.answered and question.answer:
                answered_dimensions.add(question.dimension)
        
        # Check conversation history for implied answers
        conversation_text = " ".join(
            m.content.lower() 
            for m in self.session.conversation_history 
            if m.role == "user"
        )
        
        missing = []
        for dimension in ClarificationDimension:
            if dimension not in answered_dimensions:
                # Check if dimension might be partially covered in conversation
                if not self._dimension_addressed_in_text(dimension, conversation_text):
                    missing.append(dimension)
        
        return missing
    
    def _dimension_addressed_in_text(
        self, 
        dimension: ClarificationDimension, 
        text: str
    ) -> bool:
        """Heuristic check if a dimension is addressed in text.

        Uses keyword matching to determine if a dimension may have been
        addressed in the provided text. Requires at least 2 keyword matches.

        Args:
            dimension: The clarification dimension to check for.
            text: The text to search for dimension-related keywords.

        Returns:
            True if at least 2 keywords for the dimension are found, False otherwise.
        """
        # Keywords that suggest a dimension might be addressed
        dimension_keywords = {
            ClarificationDimension.PROBLEM_DEFINITION: [
                "problem", "solve", "user", "need", "goal", "purpose"
            ],
            ClarificationDimension.FUNCTIONAL_SCOPE: [
                "feature", "must", "should", "include", "capability", "function"
            ],
            ClarificationDimension.TECHNICAL_CONSTRAINTS: [
                "python", "javascript", "typescript", "java", "framework",
                "library", "api", "database", "language"
            ],
            ClarificationDimension.OPERATIONAL_CONSTRAINTS: [
                "deploy", "security", "performance", "scale", "docker",
                "kubernetes", "cloud", "aws", "azure"
            ],
            ClarificationDimension.AGENT_EXECUTION_REQUIREMENTS: [
                "test", "output", "structure", "pattern", "convention",
                "file", "folder", "project"
            ],
        }
        
        keywords = dimension_keywords.get(dimension, [])
        matches = sum(1 for kw in keywords if kw in text)
        # Require at least 2 keyword matches to consider addressed
        return matches >= 2
    
    def needs_more_clarification(self) -> bool:
        """Check if more clarification is needed.

        Evaluates whether the clarification process should continue based on
        loop limits, unanswered questions, and missing dimensions.

        Returns:
            True if more clarification is needed, False if clarification is
            complete or loop limit has been exceeded.
        """
        # Check loop limit
        if self.session.has_exceeded_loop_limit():
            return False
        
        # Check for unanswered questions
        unanswered = self.session.get_unanswered_questions()
        if unanswered:
            return True
        
        # Check for missing dimensions
        missing = self.get_missing_dimensions()
        return len(missing) > 0
    
    def get_priority_questions(
        self, 
        max_questions: int = 5
    ) -> list[ClarificationQuestion]:
        """Get the highest priority unanswered questions.
        
        Args:
            max_questions: Maximum number of questions to return
            
        Returns:
            List of questions sorted by priority
        """
        unanswered = self.session.get_unanswered_questions()
        
        # Sort by priority (lower number = higher priority)
        sorted_questions = sorted(unanswered, key=lambda q: q.priority)
        
        return sorted_questions[:max_questions]
    
    def format_questions_for_user(
        self, 
        questions: list[ClarificationQuestion]
    ) -> str:
        """Format questions for display to the user.

        Groups questions by dimension and formats them as a numbered list
        for user-friendly presentation.

        Args:
            questions: List of clarification questions to format.

        Returns:
            A formatted string containing the questions, or empty string if
            no questions provided.
        """
        if not questions:
            return ""
        
        lines = ["To create your polished prompt, I need to clarify a few things:\n"]
        
        # Group by dimension
        by_dimension: dict[ClarificationDimension, list[ClarificationQuestion]] = {}
        for q in questions:
            if q.dimension not in by_dimension:
                by_dimension[q.dimension] = []
            by_dimension[q.dimension].append(q)
        
        question_num = 1
        for dimension in ClarificationDimension:
            if dimension not in by_dimension:
                continue
            
            dimension_questions = by_dimension[dimension]
            for q in dimension_questions:
                lines.append(f"**{question_num}.** {q.question}")
                question_num += 1
        
        lines.append("\nPlease answer each question. You can respond in any format.")
        
        return "\n".join(lines)
    
    def record_answer(
        self, 
        question_index: int, 
        answer: str
    ) -> bool:
        """Record an answer to a specific question.
        
        Args:
            question_index: Index of the question in unanswered list
            answer: The user's answer
            
        Returns:
            True if answer was recorded, False if index invalid
        """
        unanswered = self.session.get_unanswered_questions()
        if question_index < 0 or question_index >= len(unanswered):
            return False
        
        # Find the question in the full list and update it
        target_question = unanswered[question_index]
        for q in self.session.clarification_questions:
            if q.question == target_question.question:
                q.answered = True
                q.answer = answer
                return True
        
        return False
    
    def record_batch_answers(self, answers_text: str) -> int:
        """Record answers from a batch response.
        
        This attempts to parse a user's response that may answer
        multiple questions at once.
        
        Args:
            answers_text: The user's response text
            
        Returns:
            Number of questions marked as answered
        """
        # For batch answers, we mark all pending questions as answered
        # The actual parsing of specific answers happens in the LLM layer
        unanswered = self.session.get_unanswered_questions()
        answered_count = 0
        
        for q in unanswered:
            q.answered = True
            q.answer = answers_text  # Store full response, LLM will parse
            answered_count += 1
        
        return answered_count
    
    def get_all_answers_summary(self) -> str:
        """Get a summary of all answers for scope freeze.

        Compiles all answered questions grouped by dimension into a formatted
        summary. Long answers are truncated to 500 characters.

        Returns:
            A formatted string summarizing all answers, or a default message
            if no clarifications have been recorded.
        """
        lines = []
        
        for dimension in ClarificationDimension:
            dimension_questions = [
                q for q in self.session.clarification_questions
                if q.dimension == dimension and q.answered
            ]
            
            if dimension_questions:
                lines.append(f"\n**{dimension.name.replace('_', ' ').title()}:**")
                for q in dimension_questions:
                    lines.append(f"- {q.question}")
                    if q.answer:
                        # Truncate long answers
                        answer = q.answer[:500] + "..." if len(q.answer) > 500 else q.answer
                        lines.append(f"  → {answer}")
        
        return "\n".join(lines) if lines else "No clarifications recorded."
