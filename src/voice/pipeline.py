import logging
from livekit.agents import llm
from livekit.agents.pipeline import VoicePipelineAgent
from livekit.plugins import silero, openai

from voice.stt import get_stt
from voice.tts import get_tts
from voice.adapter import LangGraphLLM
from agents.orchestrator import build_agent

logger = logging.getLogger("voice-agent.pipeline")

def build_voice_agent() -> VoicePipelineAgent:
    """
    Builds and returns the configured VoicePipelineAgent with all 
    components (VAD, STT, LLM, TTS) and event listeners attached.
    """
    logger.info("Building Voice Pipeline Agent...")

    # Build the orchestrator (this loads vector stores, tools, etc.)
    logger.info("Initializing LangGraph Orchestrator...")
    orchestrator = build_agent(enable_crm=True, enable_rag=True, enable_web=True)

    # 1. Initialize Context (System Prompt / The Brain's initial state)
    # Note: We don't need a heavy system prompt here anymore because LangGraph handles it!
    initial_ctx = llm.ChatContext().append(
        role="system",
        text="You are a voice gateway. Pass messages exactly as received."
    )

    # 2. Create the Voice Pipeline Agent
    agent = VoicePipelineAgent(
        vad=silero.VAD.load(),                 # Voice Activity Detection (Tracks EOU)
        stt=get_stt(),                         # Deepgram STT (from our stt.py)
        llm=LangGraphLLM(orchestrator),        # ❤️ The Bridge! Our LangGraph Orchestrator
        tts=get_tts(),                         # OpenAI TTS (from our tts.py)
        chat_ctx=initial_ctx,
        turn_timeout=1.0                 # EOU timeout: wait 1 second of silence before answering
    )

    # 3. State Tracking & Event Listeners
    @agent.on("user_started_speaking")
    def on_user_started_speaking():
        logger.info("[STATE] 🗣️ User started speaking...")

    @agent.on("user_stopped_speaking")
    def on_user_stopped_speaking():
        logger.info("[STATE] 🤫 User stopped speaking. (EOU Triggered)")

    @agent.on("agent_started_speaking")
    def on_agent_started_speaking():
        logger.info("[STATE] 🤖 Agent started speaking...")

    @agent.on("agent_stopped_speaking")
    def on_agent_stopped_speaking():
        logger.info("[STATE] 🤐 Agent stopped speaking.")

    @agent.on("user_speech_committed")
    def on_user_speech_committed(msg: llm.ChatMessage):
        # This triggers when STT finalizes the text after EOU
        logger.info(f"[USER SAID]: {msg.content}")

    return agent
