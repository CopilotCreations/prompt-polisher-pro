"""Quality gate for validating polished prompts before final output."""

from dataclasses import dataclass
from typing import Optional
from .models import PolishedPrompt, Session


@dataclass
class QualityCheckResult:
    """Result of a single quality check."""
    
    check_name: str
    passed: bool
    message: str
    severity: str  # "error", "warning", "info"


@dataclass
class QualityGateResult:
    """Overall result of the quality gate."""
    
    passed: bool
    checks: list[QualityCheckResult]
    revision_hints: list[str]
    
    @property
    def errors(self) -> list[QualityCheckResult]:
        """Get all failed checks with error severity.

        Returns:
            list[QualityCheckResult]: List of failed quality checks with severity "error".
        """
        return [c for c in self.checks if not c.passed and c.severity == "error"]
    
    @property
    def warnings(self) -> list[QualityCheckResult]:
        """Get all failed checks with warning severity.

        Returns:
            list[QualityCheckResult]: List of failed quality checks with severity "warning".
        """
        return [c for c in self.checks if not c.passed and c.severity == "warning"]


class QualityGate:
    """Quality gate to verify polished prompts meet all requirements.
    
    Checks:
    1. No ambiguity - all sections are concrete and specific
    2. No missing decisions - all required sections are filled
    3. Fully implementable - an agent can execute without asking questions
    4. Agent-ready - format is correct and complete
    """
    
    MIN_REQUIREMENTS_COUNT = 3
    MIN_SECTION_LENGTH = 20
    
    def __init__(self, session: Session):
        """Initialize the quality gate with a session.

        Args:
            session: The session containing context and history for quality validation.
        """
        self.session = session
    
    def run_checks(self, prompt: PolishedPrompt) -> QualityGateResult:
        """Run all quality checks on a polished prompt.
        
        Args:
            prompt: The polished prompt to validate
            
        Returns:
            QualityGateResult with all check results
        """
        checks = []
        revision_hints = []
        
        # Check 1: Role is defined
        role_check = self._check_role(prompt)
        checks.append(role_check)
        if not role_check.passed:
            revision_hints.append("Define a clear role for the implementing agent")
        
        # Check 2: Objective is clear and specific
        objective_check = self._check_objective(prompt)
        checks.append(objective_check)
        if not objective_check.passed:
            revision_hints.append("Make the objective more specific and measurable")
        
        # Check 3: Non-goals are defined
        non_goals_check = self._check_non_goals(prompt)
        checks.append(non_goals_check)
        if not non_goals_check.passed:
            revision_hints.append("Add explicit non-goals to set scope boundaries")
        
        # Check 4: Functional requirements are sufficient
        functional_check = self._check_functional_requirements(prompt)
        checks.append(functional_check)
        if not functional_check.passed:
            revision_hints.append("Add more detailed functional requirements")
        
        # Check 5: Technical requirements are specified
        technical_check = self._check_technical_requirements(prompt)
        checks.append(technical_check)
        if not technical_check.passed:
            revision_hints.append("Specify technical constraints (language, framework, etc.)")
        
        # Check 6: Architecture guidelines exist
        architecture_check = self._check_architecture(prompt)
        checks.append(architecture_check)
        if not architecture_check.passed:
            revision_hints.append("Add architecture guidelines for code organization")
        
        # Check 7: Data models are defined (if applicable)
        data_check = self._check_data_models(prompt)
        checks.append(data_check)
        
        # Check 8: Edge cases are considered
        edge_cases_check = self._check_edge_cases(prompt)
        checks.append(edge_cases_check)
        if not edge_cases_check.passed:
            revision_hints.append("Consider and document edge cases and failure modes")
        
        # Check 9: Testing requirements exist
        testing_check = self._check_testing(prompt)
        checks.append(testing_check)
        if not testing_check.passed:
            revision_hints.append("Specify testing requirements")
        
        # Check 10: Delivery format is specified
        delivery_check = self._check_delivery_format(prompt)
        checks.append(delivery_check)
        if not delivery_check.passed:
            revision_hints.append("Specify the expected output format and structure")
        
        # Check 11: No ambiguous language
        ambiguity_check = self._check_ambiguity(prompt)
        checks.append(ambiguity_check)
        if not ambiguity_check.passed:
            revision_hints.append("Remove ambiguous language (should, might, possibly)")
        
        # Overall pass/fail
        errors = [c for c in checks if not c.passed and c.severity == "error"]
        passed = len(errors) == 0
        
        return QualityGateResult(
            passed=passed,
            checks=checks,
            revision_hints=revision_hints,
        )
    
    def _check_role(self, prompt: PolishedPrompt) -> QualityCheckResult:
        """Check that the role field is defined with sufficient detail.

        Args:
            prompt: The polished prompt to validate.

        Returns:
            QualityCheckResult indicating pass/fail with severity "error" if missing.
        """
        if not prompt.role or len(prompt.role.strip()) < self.MIN_SECTION_LENGTH:
            return QualityCheckResult(
                check_name="role_defined",
                passed=False,
                message="Role must be defined with sufficient detail",
                severity="error",
            )
        return QualityCheckResult(
            check_name="role_defined",
            passed=True,
            message="Role is properly defined",
            severity="info",
        )
    
    def _check_objective(self, prompt: PolishedPrompt) -> QualityCheckResult:
        """Check that the objective is clear, specific, and measurable.

        Args:
            prompt: The polished prompt to validate.

        Returns:
            QualityCheckResult indicating pass/fail with severity "error" if unclear.
        """
        if not prompt.objective or len(prompt.objective.strip()) < self.MIN_SECTION_LENGTH:
            return QualityCheckResult(
                check_name="objective_clear",
                passed=False,
                message="Objective must be specific and measurable",
                severity="error",
            )
        return QualityCheckResult(
            check_name="objective_clear",
            passed=True,
            message="Objective is clear and specific",
            severity="info",
        )
    
    def _check_non_goals(self, prompt: PolishedPrompt) -> QualityCheckResult:
        """Check that at least one non-goal is defined to set scope boundaries.

        Args:
            prompt: The polished prompt to validate.

        Returns:
            QualityCheckResult indicating pass/fail with severity "warning" if missing.
        """
        if not prompt.non_goals or len(prompt.non_goals) < 1:
            return QualityCheckResult(
                check_name="non_goals_defined",
                passed=False,
                message="At least one non-goal should be specified to set boundaries",
                severity="warning",
            )
        return QualityCheckResult(
            check_name="non_goals_defined",
            passed=True,
            message="Non-goals are defined",
            severity="info",
        )
    
    def _check_functional_requirements(
        self, 
        prompt: PolishedPrompt
    ) -> QualityCheckResult:
        """Check that functional requirements meet the minimum count threshold.

        Args:
            prompt: The polished prompt to validate.

        Returns:
            QualityCheckResult indicating pass/fail with severity "error" if
            fewer than MIN_REQUIREMENTS_COUNT functional requirements exist.
        """
        if len(prompt.functional_requirements) < self.MIN_REQUIREMENTS_COUNT:
            return QualityCheckResult(
                check_name="functional_requirements",
                passed=False,
                message=f"At least {self.MIN_REQUIREMENTS_COUNT} functional requirements needed",
                severity="error",
            )
        return QualityCheckResult(
            check_name="functional_requirements",
            passed=True,
            message="Functional requirements are sufficient",
            severity="info",
        )
    
    def _check_technical_requirements(
        self, 
        prompt: PolishedPrompt
    ) -> QualityCheckResult:
        """Check that at least one technical requirement is specified.

        Args:
            prompt: The polished prompt to validate.

        Returns:
            QualityCheckResult indicating pass/fail with severity "error" if missing.
        """
        if len(prompt.technical_requirements) < 1:
            return QualityCheckResult(
                check_name="technical_requirements",
                passed=False,
                message="Technical requirements must be specified",
                severity="error",
            )
        return QualityCheckResult(
            check_name="technical_requirements",
            passed=True,
            message="Technical requirements are specified",
            severity="info",
        )
    
    def _check_architecture(self, prompt: PolishedPrompt) -> QualityCheckResult:
        """Check that at least one architecture guideline is provided.

        Args:
            prompt: The polished prompt to validate.

        Returns:
            QualityCheckResult indicating pass/fail with severity "warning" if missing.
        """
        if len(prompt.architecture_guidelines) < 1:
            return QualityCheckResult(
                check_name="architecture_guidelines",
                passed=False,
                message="Architecture guidelines should be provided",
                severity="warning",
            )
        return QualityCheckResult(
            check_name="architecture_guidelines",
            passed=True,
            message="Architecture guidelines are provided",
            severity="info",
        )
    
    def _check_data_models(self, prompt: PolishedPrompt) -> QualityCheckResult:
        """Check that data models are defined if applicable to the project.

        This check always passes but issues a warning if no data models are defined,
        as they may not be required for all projects.

        Args:
            prompt: The polished prompt to validate.

        Returns:
            QualityCheckResult that always passes, with an informational message
            if models are defined or a warning suggestion if not.
        """
        # Data models might not be needed for all projects
        if len(prompt.data_models) < 1:
            return QualityCheckResult(
                check_name="data_models",
                passed=True,  # Warning only, not a failure
                message="Consider defining data models if applicable",
                severity="warning",
            )
        return QualityCheckResult(
            check_name="data_models",
            passed=True,
            message="Data models are defined",
            severity="info",
        )
    
    def _check_edge_cases(self, prompt: PolishedPrompt) -> QualityCheckResult:
        """Check that at least two edge cases or failure modes are documented.

        Args:
            prompt: The polished prompt to validate.

        Returns:
            QualityCheckResult indicating pass/fail with severity "warning" if
            fewer than 2 edge cases are documented.
        """
        if len(prompt.edge_cases) < 2:
            return QualityCheckResult(
                check_name="edge_cases",
                passed=False,
                message="At least 2 edge cases or failure modes should be documented",
                severity="warning",
            )
        return QualityCheckResult(
            check_name="edge_cases",
            passed=True,
            message="Edge cases are documented",
            severity="info",
        )
    
    def _check_testing(self, prompt: PolishedPrompt) -> QualityCheckResult:
        """Check that at least one testing requirement is specified.

        Args:
            prompt: The polished prompt to validate.

        Returns:
            QualityCheckResult indicating pass/fail with severity "warning" if missing.
        """
        if len(prompt.testing_requirements) < 1:
            return QualityCheckResult(
                check_name="testing_requirements",
                passed=False,
                message="Testing requirements must be specified",
                severity="warning",
            )
        return QualityCheckResult(
            check_name="testing_requirements",
            passed=True,
            message="Testing requirements are specified",
            severity="info",
        )
    
    def _check_delivery_format(self, prompt: PolishedPrompt) -> QualityCheckResult:
        """Check that the delivery format is specified with sufficient detail.

        Args:
            prompt: The polished prompt to validate.

        Returns:
            QualityCheckResult indicating pass/fail with severity "error" if
            delivery format is missing or too short (less than 10 characters).
        """
        if not prompt.delivery_format or len(prompt.delivery_format) < 10:
            return QualityCheckResult(
                check_name="delivery_format",
                passed=False,
                message="Delivery format must be specified",
                severity="error",
            )
        return QualityCheckResult(
            check_name="delivery_format",
            passed=True,
            message="Delivery format is specified",
            severity="info",
        )
    
    def _check_ambiguity(self, prompt: PolishedPrompt) -> QualityCheckResult:
        """Check for ambiguous language patterns in all prompt sections.

        Scans all text fields for words and phrases that indicate uncertainty
        or lack of specificity, such as "should", "might", "possibly", "etc".

        Args:
            prompt: The polished prompt to validate.

        Returns:
            QualityCheckResult indicating pass/fail with severity "warning" if
            ambiguous language is found. The message includes up to 5 examples
            of ambiguous words detected.
        """
        ambiguous_words = [
            "should", "might", "possibly", "maybe", "could", 
            "probably", "sometimes", "often", "usually",
            "as needed", "if necessary", "when appropriate",
            "etc", "and so on", "similar", "like"
        ]
        
        # Combine all text for checking
        all_text = " ".join([
            prompt.role,
            prompt.objective,
            " ".join(prompt.non_goals),
            " ".join(prompt.functional_requirements),
            " ".join(prompt.technical_requirements),
            " ".join(prompt.architecture_guidelines),
            " ".join(prompt.data_models),
            " ".join(prompt.edge_cases),
            " ".join(prompt.testing_requirements),
            prompt.delivery_format,
        ]).lower()
        
        found_ambiguous = [w for w in ambiguous_words if w in all_text]
        
        if found_ambiguous:
            return QualityCheckResult(
                check_name="no_ambiguity",
                passed=False,
                message=f"Found ambiguous language: {', '.join(found_ambiguous[:5])}",
                severity="warning",
            )
        return QualityCheckResult(
            check_name="no_ambiguity",
            passed=True,
            message="No ambiguous language detected",
            severity="info",
        )
