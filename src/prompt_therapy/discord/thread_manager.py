"""Discord thread management for polishing sessions."""

import logging
from datetime import datetime, timedelta
from typing import Optional
import discord

logger = logging.getLogger(__name__)


class ThreadManager:
    """Manages Discord threads for polishing sessions.
    
    Responsibilities:
    - Create private threads for /polish sessions
    - Lock threads after completion
    - Pin final prompts
    - Handle thread timeout/cleanup
    """
    
    THREAD_NAME_PREFIX = "🛋️ Prompt Therapy"
    THREAD_AUTO_ARCHIVE_DURATION = 60  # minutes
    
    def __init__(self, bot: discord.Bot):
        """Initialize the ThreadManager.
        
        Args:
            bot: The Discord bot instance.
        """
        self.bot = bot
    
    async def create_polishing_thread(
        self,
        interaction: discord.Interaction,
        idea_preview: str,
    ) -> Optional[discord.Thread]:
        """Create a private thread for a polishing session.
        
        Args:
            interaction: The slash command interaction
            idea_preview: First 50 chars of the idea for thread name
            
        Returns:
            The created thread or None if failed
        """
        try:
            channel = interaction.channel
            
            # Ensure we're in a text channel that supports threads
            if not isinstance(channel, (discord.TextChannel, discord.ForumChannel)):
                logger.error(f"Channel type {type(channel)} does not support threads")
                return None
            
            # Create thread name
            preview = idea_preview[:40] + "..." if len(idea_preview) > 40 else idea_preview
            thread_name = f"{self.THREAD_NAME_PREFIX}: {preview}"
            
            # Create private thread
            thread = await channel.create_thread(
                name=thread_name,
                type=discord.ChannelType.private_thread,
                auto_archive_duration=self.THREAD_AUTO_ARCHIVE_DURATION,
                reason=f"Prompt Therapy session for {interaction.user.name}",
            )
            
            # Add the user to the thread
            await thread.add_user(interaction.user)
            
            logger.info(
                f"Created thread {thread.id} for user {interaction.user.id}"
            )
            return thread
            
        except discord.Forbidden:
            logger.error("Bot lacks permission to create threads")
            return None
        except discord.HTTPException as e:
            logger.error(f"Failed to create thread: {e}")
            return None
    
    async def lock_thread(self, thread: discord.Thread) -> bool:
        """Lock a thread after session completion.
        
        Args:
            thread: The thread to lock
            
        Returns:
            True if locked successfully
        """
        try:
            await thread.edit(
                locked=True,
                archived=False,  # Keep visible but locked
                reason="Therapy session completed",
            )
            logger.info(f"Locked thread {thread.id}")
            return True
        except discord.HTTPException as e:
            logger.error(f"Failed to lock thread {thread.id}: {e}")
            return False
    
    async def archive_thread(self, thread: discord.Thread) -> bool:
        """Archive an abandoned or timed-out thread.
        
        Args:
            thread: The thread to archive
            
        Returns:
            True if archived successfully
        """
        try:
            await thread.edit(
                archived=True,
                locked=True,
                reason="Therapy session abandoned/timed out",
            )
            logger.info(f"Archived thread {thread.id}")
            return True
        except discord.HTTPException as e:
            logger.error(f"Failed to archive thread {thread.id}: {e}")
            return False
    
    async def pin_message(self, message: discord.Message) -> bool:
        """Pin the final polished prompt.
        
        Args:
            message: The message containing the final prompt
            
        Returns:
            True if pinned successfully
        """
        try:
            await message.pin(reason="Final polished prompt")
            logger.info(f"Pinned message {message.id}")
            return True
        except discord.HTTPException as e:
            logger.error(f"Failed to pin message {message.id}: {e}")
            return False
    
    async def send_completion_message(
        self,
        thread: discord.Thread,
        prompt_content: str,
    ) -> Optional[discord.Message]:
        """Send the final polished prompt and complete the session.
        
        Args:
            thread: The thread to send to
            prompt_content: The polished prompt content
            
        Returns:
            The sent message or None if failed
        """
        try:
            # Discord has a 2000 character limit, split if needed
            if len(prompt_content) <= 1990:
                message = await thread.send(f"```markdown\n{prompt_content}\n```")
            else:
                # Send as file attachment for long prompts
                file = discord.File(
                    fp=prompt_content.encode('utf-8'),
                    filename="polished_prompt.md",
                )
                message = await thread.send(
                    content="✨ **Your polished prompt is ready!**\n\n"
                            "The prompt is attached as a file because it exceeds "
                            "Discord's message limit.",
                    file=file,
                )
            
            # Pin the message
            await self.pin_message(message)
            
            # Send completion notice
            await thread.send(
                "───────────────────────\n"
                "✅ **Session Complete**\n\n"
                "Your agent-ready prompt is pinned above. "
                "Copy it directly to GitHub Copilot or your preferred AI coding assistant.\n\n"
                "This thread is now locked. Start a new session with `/polish` anytime."
            )
            
            # Lock the thread
            await self.lock_thread(thread)
            
            return message
            
        except discord.HTTPException as e:
            logger.error(f"Failed to send completion message: {e}")
            return None
    
    async def send_timeout_message(self, thread: discord.Thread) -> None:
        """Send a timeout message and archive the thread.
        
        Args:
            thread: The thread that timed out
        """
        try:
            await thread.send(
                "⏰ **Session Timed Out**\n\n"
                "This polishing session has been inactive for too long and has been closed.\n\n"
                "Start a new session anytime with `/polish`."
            )
            await self.archive_thread(thread)
        except discord.HTTPException as e:
            logger.error(f"Failed to send timeout message: {e}")
    
    async def send_error_message(
        self,
        thread: discord.Thread,
        error_type: str,
    ) -> None:
        """Send an error message to the thread.
        
        Args:
            thread: The thread to send to
            error_type: Type of error that occurred
        """
        error_messages = {
            "safety": (
                "🚫 **Request Declined**\n\n"
                "This project idea has been flagged as potentially harmful "
                "and cannot be processed. Please submit a different project idea."
            ),
            "rate_limit": (
                "⏳ **Rate Limit Reached**\n\n"
                "You've exceeded the maximum number of clarification rounds. "
                "Please start a new session with a more complete initial description."
            ),
            "internal": (
                "❌ **Internal Error**\n\n"
                "An unexpected error occurred. Please try again later or "
                "start a new session with `/polish`."
            ),
        }
        
        message = error_messages.get(error_type, error_messages["internal"])
        
        try:
            await thread.send(message)
            await self.archive_thread(thread)
        except discord.HTTPException as e:
            logger.error(f"Failed to send error message: {e}")
    
    def get_thread_by_id(self, thread_id: int) -> Optional[discord.Thread]:
        """Get a thread by its ID.
        
        Args:
            thread_id: The thread ID
            
        Returns:
            The thread or None if not found
        """
        return self.bot.get_channel(thread_id)
