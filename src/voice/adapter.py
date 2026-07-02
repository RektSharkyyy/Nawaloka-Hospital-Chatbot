import logging
import asyncio
from livekit.agents import llm
from agents.orchestrator import AgentOrchestrator

logger = logging.getLogger("voice-agent.adapter")


class LangGraphLLMStream(llm.LLMStream):
    def __init__(self, orchestrator: AgentOrchestrator, chat_ctx: llm.ChatContext):
        # Initialize the base LLMStream
        super().__init__(chat_ctx=chat_ctx, fnc_ctx=None)
        
        self.orchestrator = orchestrator
        self._yielded = False
        
        # Find the last thing the user said from the LiveKit context
        last_msg = chat_ctx.messages[-1]
        self.user_message = last_msg.content if last_msg.role == "user" else ""
        
        logger.info(f"Adapter received query: {self.user_message}")
        
        # Start the LangGraph Orchestrator in the background immediately
        self._task = asyncio.create_task(self._run_orchestrator())

    async def _run_orchestrator(self):
        # We use a default user_id/session_id for testing. 
        # In a real app, you can get this from ctx.room.participants
        response = await self.orchestrator.achat(
            user_message=self.user_message,
            user_id="livekit_user",
            session_id="livekit_session"
        )
        return response.answer

    async def __anext__(self) -> llm.ChatChunk:
        """
        LiveKit calls this to get the text chunks to send to TTS.
        """
        if self._yielded:
            # We already sent the answer, stop the stream
            raise StopAsyncIteration

        # Wait for LangGraph to finish processing
        try:
            answer = await self._task
        except Exception as e:
            logger.error(f"Orchestrator failed: {e}")
            answer = "I'm sorry, I encountered an error while thinking."

        self._yielded = True
        logger.info(f"Adapter sending response to TTS: {answer}")
        
        # Yield the entire response as one chunk to the TTS
        return llm.ChatChunk(
            choices=[
                llm.Choice(
                    delta=llm.ChoiceDelta(role="assistant", content=answer),
                    index=0,
                )
            ]
        )


class LangGraphLLM(llm.LLM):
    """
    Custom LiveKit LLM Plugin that wraps our LangGraph Orchestrator.
    """
    def __init__(self, orchestrator: AgentOrchestrator):
        super().__init__()
        self.orchestrator = orchestrator

    def chat(self, chat_ctx: llm.ChatContext, fnc_ctx: llm.FunctionContext | None = None, **kwargs) -> LangGraphLLMStream:
        """
        This is triggered by LiveKit right after the User stops speaking (EOU).
        """
        return LangGraphLLMStream(self.orchestrator, chat_ctx)
