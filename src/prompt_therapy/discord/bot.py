"""Discord bot implementation for Prompt Therapy."""

import logging
import asyncio
from typing import Optional
import discord
from discord import app_commands
from discord.ext import commands, tasks

from .thread_manager import ThreadManager
from ..core.state_machine import State, StateMachine, StateTransitionError
from ..core.models import Session, ClarificationQuestion
from ..core.clarification_engine import ClarificationEngine
from ..core.quality_gate import QualityGate
from ..llm.client import LLMClient
from ..persistence.database import Database
from ..persistence.repository import SessionRepository

logger = logging.getLogger(__name__)


class PromptTherapyBot(commands.Bot):
    """Main Discord bot for Prompt Therapy.
    
    Manages the therapy workflow through Discord interactions.
    """
    
    def __init__(
        self,
        openai_api_key: str,
        openai_base_url: Optional[str] = None,
        db_path: str = "prompt_therapy.db",
        session_timeout_minutes: int = 60,
        **kwargs,
    ):
        """Initialize the Prompt Therapy Discord bot.

        Args:
            openai_api_key: API key for OpenAI services.
            openai_base_url: Optional custom base URL for OpenAI API.
            db_path: Path to the SQLite database file.
            session_timeout_minutes: Minutes before a session is considered abandoned.
            **kwargs: Additional arguments passed to commands.Bot.
        """
        intents = discord.Intents.default()
        intents.message_content = True
        intents.guilds = True
        
        super().__init__(
            command_prefix="!",  # Not used, but required
            intents=intents,
            **kwargs,
        )
        
        # Initialize components
        self.database = Database(db_path)
        self.repository = SessionRepository(self.database)
        self.llm_client = LLMClient(openai_api_key, openai_base_url)
        self.thread_manager = ThreadManager(self)
        self.session_timeout_minutes = session_timeout_minutes
        
        # Track active sessions by thread ID
        self._active_sessions: dict[int, str] = {}  # thread_id -> session_id
    
    async def setup_hook(self) -> None:
        """Set up the bot during startup.

        Registers slash commands, starts background tasks, and syncs
        commands with Discord.
        """
        # Register slash commands
        self.tree.add_command(self._polish_command())
        
        # Start background tasks
        self.cleanup_abandoned_sessions.start()
        
        # Sync commands
        await self.tree.sync()
        logger.info("Slash commands synced")
    
    async def on_ready(self) -> None:
        """Handle the bot ready event.

        Called when the bot has successfully connected to Discord and
        is ready to receive events.
        """
        logger.info(f"Bot is ready! Logged in as {self.user}")
    
    async def on_message(self, message: discord.Message) -> None:
        """Handle incoming messages in polishing threads.

        Filters out bot messages and non-thread messages, then processes
        user messages within active polishing sessions.

        Args:
            message: The Discord message to process.
        """
        # Ignore bot messages
        if message.author.bot:
            return
        
        # Check if message is in an active polishing thread
        if not isinstance(message.channel, discord.Thread):
            return
        
        thread_id = message.channel.id
        session = self.repository.get_session_by_thread(str(thread_id))
        
        if not session:
            return
        
        # Process the message in the context of the session
        await self._handle_session_message(message, session)
    
    def _polish_command(self) -> app_commands.Command:
        """Create the /polish slash command.

        Returns:
            The configured Discord application command for polishing prompts.
        """
        @app_commands.command(
            name="polish",
            description="Transform your rough idea into an agent-ready implementation prompt"
        )
        @app_commands.describe(
            idea="Describe your project idea - be as detailed as you like"
        )
        async def polish(
            interaction: discord.Interaction,
            idea: str,
        ) -> None:
            await self._handle_polish_command(interaction, idea)
        
        return polish
    
    async def _handle_polish_command(
        self,
        interaction: discord.Interaction,
        idea: str,
    ) -> None:
        """Handle the /polish slash command.

        Creates a private thread for the polishing session, performs safety
        checks on the idea, initializes the session, and starts the
        clarification workflow.

        Args:
            interaction: The Discord interaction from the slash command.
            idea: The user's initial project idea to polish.
        """
        # Defer response since we'll be doing async work
        await interaction.response.defer(ephemeral=True)
        
        try:
            # Safety check
            is_safe, reason = await self.llm_client.check_safety(idea)
            if not is_safe:
                await interaction.followup.send(
                    f"❌ This request cannot be processed: {reason}",
                    ephemeral=True,
                )
                return
            
            # Create private thread
            thread = await self.thread_manager.create_polishing_thread(
                interaction, idea
            )
            
            if not thread:
                await interaction.followup.send(
                    "❌ Failed to create polishing thread. "
                    "Please ensure the bot has permission to create threads.",
                    ephemeral=True,
                )
                return
            
            # Create session
            session = self.repository.create_session(
                thread_id=str(thread.id),
                user_id=str(interaction.user.id),
                guild_id=str(interaction.guild_id),
                initial_idea=idea,
            )
            
            # Track active session
            self._active_sessions[thread.id] = session.session_id
            
            # Transition to INTAKE state
            state_machine = StateMachine.deserialize(session.state_machine_data)
            state_machine.transition(State.INTAKE)
            session.state_machine_data = state_machine.serialize()
            
            # Generate intake response
            intake_response = await self.llm_client.process_intake(session)
            
            # Add to conversation history
            session.add_message("user", idea, "INIT")
            session.add_message("assistant", intake_response.content, "INTAKE")
            
            # Transition to CLARIFICATION
            state_machine.transition(State.CLARIFICATION)
            session.state_machine_data = state_machine.serialize()
            session.clarification_loop_count = 1
            
            # Generate initial clarification questions
            clarification_response = await self.llm_client.generate_clarification_questions(
                session
            )
            
            # Store questions
            session.clarification_questions.extend(
                clarification_response.generated_questions
            )
            session.add_message(
                "assistant", 
                clarification_response.content, 
                "CLARIFICATION"
            )
            
            # Save session
            self.repository.update_session(session)
            
            # Send messages to thread
            await thread.send(
                f"👋 <@{interaction.user.id}> Welcome to your polishing session!\n\n"
                f"{intake_response.content}"
            )
            await thread.send(clarification_response.content)
            
            # Confirm to user
            await interaction.followup.send(
                f"✨ Your polishing session has started in {thread.mention}",
                ephemeral=True,
            )
            
        except Exception as e:
            logger.exception("Error handling /polish command")
            await interaction.followup.send(
                "❌ An error occurred. Please try again.",
                ephemeral=True,
            )
    
    async def _handle_session_message(
        self,
        message: discord.Message,
        session: Session,
    ) -> None:
        """Handle a message in an active polishing session.

        Routes the message to the appropriate handler based on the current
        state of the session's state machine.

        Args:
            message: The Discord message from the user.
            session: The active polishing session.
        """
        thread = message.channel
        user_content = message.content.strip()
        
        # Reconstruct state machine
        state_machine = StateMachine.deserialize(session.state_machine_data)
        current_state = state_machine.state
        
        # Add user message to history
        session.add_message("user", user_content, current_state.name)
        
        try:
            if current_state == State.CLARIFICATION:
                await self._handle_clarification_response(
                    thread, session, state_machine, user_content
                )
            elif current_state == State.SCOPE_FREEZE:
                await self._handle_scope_confirmation(
                    thread, session, state_machine, user_content
                )
            else:
                # Unexpected state for user input
                await thread.send(
                    "⚠️ Please wait for the current step to complete."
                )
                
        except Exception as e:
            logger.exception(f"Error handling session message: {e}")
            await self.thread_manager.send_error_message(thread, "internal")
    
    async def _handle_clarification_response(
        self,
        thread: discord.Thread,
        session: Session,
        state_machine: StateMachine,
        user_response: str,
    ) -> None:
        """Handle user response to clarification questions.

        Records user answers, generates follow-up questions or transitions
        to scope freeze if clarification is complete.

        Args:
            thread: The Discord thread for the session.
            session: The active polishing session.
            state_machine: The session's state machine.
            user_response: The user's response text.
        """
        # Check loop limit
        if session.has_exceeded_loop_limit():
            await self.thread_manager.send_error_message(thread, "rate_limit")
            state_machine.transition(State.ABANDONED)
            session.state_machine_data = state_machine.serialize()
            self.repository.update_session(session)
            return
        
        # Record answers
        clarification_engine = ClarificationEngine(session)
        clarification_engine.record_batch_answers(user_response)
        
        # Show typing indicator
        async with thread.typing():
            # Generate next response
            response = await self.llm_client.generate_clarification_questions(
                session, user_response
            )
        
        if response.ready_for_next_state:
            # Transition to SCOPE_FREEZE
            state_machine.transition(State.SCOPE_FREEZE)
            session.state_machine_data = state_machine.serialize()
            
            # Generate scope summary
            async with thread.typing():
                scope_response = await self.llm_client.generate_scope_summary(session)
            
            session.scope_summary = scope_response.content
            session.add_message("assistant", scope_response.content, "SCOPE_FREEZE")
            self.repository.update_session(session)
            
            await thread.send(scope_response.content)
        else:
            # More clarification needed
            session.clarification_loop_count += 1
            session.clarification_questions.extend(response.generated_questions)
            session.add_message("assistant", response.content, "CLARIFICATION")
            self.repository.update_session(session)
            
            await thread.send(response.content)
    
    async def _handle_scope_confirmation(
        self,
        thread: discord.Thread,
        session: Session,
        state_machine: StateMachine,
        user_response: str,
    ) -> None:
        """Handle scope confirmation or change requests.

        If the user confirms, proceeds to prompt compilation and quality
        checks. If the user requests changes, returns to clarification.

        Args:
            thread: The Discord thread for the session.
            session: The active polishing session.
            state_machine: The session's state machine.
            user_response: The user's confirmation or change request.
        """
        # Check for confirmation keywords
        confirmation_keywords = ["confirm", "yes", "approved", "correct", "lgtm", "looks good"]
        is_confirmed = any(kw in user_response.lower() for kw in confirmation_keywords)
        
        if is_confirmed:
            session.scope_confirmed = True
            
            # Transition to COMPILATION
            state_machine.transition(State.COMPILATION, confirmed=True)
            session.state_machine_data = state_machine.serialize()
            
            await thread.send(
                "✅ Scope confirmed! Now compiling your polished prompt...\n\n"
                "This may take a moment."
            )
            
            # Compile the prompt
            async with thread.typing():
                compile_response = await self.llm_client.compile_prompt(session)
            
            if not compile_response.parsed_prompt:
                await self.thread_manager.send_error_message(thread, "internal")
                return
            
            # Transition to QUALITY_GATE
            state_machine.transition(State.QUALITY_GATE)
            session.state_machine_data = state_machine.serialize()
            
            # Run quality checks
            quality_gate = QualityGate(session)
            result = quality_gate.run_checks(compile_response.parsed_prompt)
            
            max_revisions = 3
            revision_count = 0
            current_prompt = compile_response.content
            current_parsed = compile_response.parsed_prompt
            
            while not result.passed and revision_count < max_revisions:
                revision_count += 1
                logger.info(f"Quality gate revision {revision_count}")
                
                # Revise the prompt
                async with thread.typing():
                    revised = await self.llm_client.revise_prompt(
                        session, current_prompt, result.revision_hints
                    )
                
                if revised.parsed_prompt:
                    current_prompt = revised.content
                    current_parsed = revised.parsed_prompt
                    result = quality_gate.run_checks(current_parsed)
                else:
                    break
            
            # Transition to FINAL_OUTPUT
            state_machine.transition(State.FINAL_OUTPUT)
            session.state_machine_data = state_machine.serialize()
            session.polished_prompt = current_parsed
            
            # Send final output
            final_markdown = current_parsed.to_markdown()
            await self.thread_manager.send_completion_message(thread, final_markdown)
            
            # Transition to COMPLETED
            state_machine.transition(State.COMPLETED)
            session.state_machine_data = state_machine.serialize()
            session.add_message("assistant", final_markdown, "FINAL_OUTPUT")
            self.repository.update_session(session)
            
            # Clean up tracking
            if thread.id in self._active_sessions:
                del self._active_sessions[thread.id]
            
        else:
            # User wants changes
            session.add_message("user", user_response, "SCOPE_FREEZE")
            
            # Transition back to CLARIFICATION
            state_machine.transition(State.CLARIFICATION)
            session.state_machine_data = state_machine.serialize()
            session.scope_confirmed = False
            
            # Generate follow-up questions based on feedback
            async with thread.typing():
                response = await self.llm_client.generate_clarification_questions(
                    session, user_response
                )
            
            session.clarification_loop_count += 1
            session.clarification_questions.extend(response.generated_questions)
            session.add_message("assistant", response.content, "CLARIFICATION")
            self.repository.update_session(session)
            
            await thread.send(
                "📝 Got it, let me clarify those points.\n\n" + response.content
            )
    
    @tasks.loop(minutes=15)
    async def cleanup_abandoned_sessions(self) -> None:
        """Clean up abandoned sessions periodically.

        Runs every 15 minutes to find sessions that have exceeded the
        timeout threshold, notifies users, and marks sessions as abandoned.
        """
        try:
            abandoned = self.repository.get_abandoned_sessions(
                timeout_minutes=self.session_timeout_minutes
            )
            
            for session in abandoned:
                thread_id = int(session.thread_id)
                thread = self.thread_manager.get_thread_by_id(thread_id)
                
                if thread:
                    await self.thread_manager.send_timeout_message(thread)
                
                # Mark session as abandoned
                state_machine = StateMachine.deserialize(session.state_machine_data)
                if state_machine.can_transition(State.ABANDONED):
                    state_machine.transition(State.ABANDONED)
                    session.state_machine_data = state_machine.serialize()
                    self.repository.update_session(session)
                
                # Clean up tracking
                if thread_id in self._active_sessions:
                    del self._active_sessions[thread_id]
                
                logger.info(f"Cleaned up abandoned session {session.session_id}")
                
        except Exception as e:
            logger.exception(f"Error in cleanup task: {e}")
    
    @cleanup_abandoned_sessions.before_loop
    async def before_cleanup(self) -> None:
        """Wait for bot to be ready before starting cleanup task.

        Ensures the bot is fully connected to Discord before the
        cleanup background task begins execution.
        """
        await self.wait_until_ready()
