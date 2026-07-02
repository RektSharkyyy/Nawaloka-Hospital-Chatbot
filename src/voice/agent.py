"""
agent.py
========
Nawaloka Hospital Voice Agent — Single Source of Truth

This file combines all voice components into one clean, readable module:
  ┌─────────────────────────────────────────────┐
  │           VOICE PIPELINE FLOW               │
  │                                             │
  │  [Microphone]                               │
  │      │                                      │
  │      ▼                                      │
  │  [VAD - Silero]  ← detects EOU             │
  │      │                                      │
  │      ▼                                      │
  │  [STT - Deepgram Nova-2]  ← voice → text   │
  │      │                                      │
  │      ▼                                      │
  │  [LLM - LangGraph Orchestrator]  ← brain   │
  │      │                                      │
  │      ▼                                      │
  │  [TTS - ElevenLabs Sarah]  ← text → voice  │
  │      │                                      │
  │      ▼                                      │
  │  [Speaker]                                  │
  └─────────────────────────────────────────────┘
"""

from __future__ import annotations

import asyncio
import logging
import os

from livekit.agents import llm
from livekit.agents.voice import Agent
from livekit.plugins import deepgram, elevenlabs, silero

from agents.orchestrator import AgentOrchestrator, build_agent

logger = logging.getLogger("voice-agent")


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 1: STT — The Ears (Speech → Text)
# ─────────────────────────────────────────────────────────────────────────────

def _build_stt() -> deepgram.STT:
    """
    Deepgram Nova-2 STT.
    - Fastest real-time transcription model available.
    - Supports Sinhala ('si') and English ('en-US').
    - Change language to 'si' for Sinhala production use.
    """
    return deepgram.STT(
        language="en-US",   # 'si' for Sinhala | 'en-US' for English
        model="nova-2",
    )


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 2: TTS — The Mouth (Text → Speech)
# ─────────────────────────────────────────────────────────────────────────────

# ElevenLabs Voice IDs (Free tier voices)
VOICE_SARAH  = "EXAVITQu4vr4xnSDxMaL"   # Professional, Reassuring Female ⭐ (hospital)
VOICE_ERIC   = "cjVigY5qzO86Huf0OWal"   # Smooth, Perfect for agentic use cases
VOICE_RIVER  = "SAz9YHcvj6GT2YYXdXww"   # Calm, Neutral, Informative

def _build_tts() -> elevenlabs.TTS:
    """
    ElevenLabs Multilingual TTS.
    - 'eleven_multilingual_v2' supports Sinhala natively.
    - 'Sarah' voice is warm and professional — ideal for a hospital chatbot.
    - Switch VOICE_* constant above to change the voice.
    """
    return elevenlabs.TTS(
        voice_id=VOICE_SARAH,
        model="eleven_multilingual_v2",
    )


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 3: LLM Adapter — The Bridge (LiveKit ↔ LangGraph)
# ─────────────────────────────────────────────────────────────────────────────

class _LangGraphStream(llm.LLMStream):
    """
    Streams a response from the LangGraph Orchestrator back to LiveKit's TTS.

    v1.6 API:
      - LLMStream.__init__(llm, *, chat_ctx, tools, conn_options)
      - ChatChunk(id=str, delta=ChoiceDelta | None)    ← no choices list
      - ChoiceDelta(role=..., content=...)
    """

    def __init__(
        self,
        llm_instance: "LangGraphLLM",
        orchestrator: AgentOrchestrator,
        chat_ctx: llm.ChatContext,
        tools: list,
        conn_options,
    ):
        super().__init__(llm_instance, chat_ctx=chat_ctx, tools=tools, conn_options=conn_options)
        self._yielded = False

        # Extract the last user message from the chat context
        user_message = ""
        for msg in reversed(chat_ctx.messages):
            if hasattr(msg, "role") and msg.role == "user":
                user_message = msg.content if isinstance(msg.content, str) else str(msg.content)
                break
        self._user_message = user_message
        logger.info(f"[ADAPTER] Received query -> \"{self._user_message[:80]}\"")

        # Fire off the LangGraph call immediately (non-blocking)
        self._task = asyncio.create_task(
            orchestrator.achat(
                user_message=self._user_message,
                user_id="livekit_user",
                session_id="livekit_session",
            )
        )

    async def __anext__(self) -> llm.ChatChunk:
        if self._yielded:
            raise StopAsyncIteration

        try:
            response = await self._task
            answer   = response.answer
        except Exception as exc:
            logger.error(f"[ADAPTER] Orchestrator error: {exc}", exc_info=True)
            answer = "I'm sorry, something went wrong. Please try again."

        self._yielded = True
        logger.info(f"[ADAPTER] Sending to TTS -> \"{answer[:80]}...\"")

        # v1.6: ChatChunk has id + delta directly (no choices list)
        return llm.ChatChunk(
            id="langgraph-response",
            delta=llm.ChoiceDelta(role="assistant", content=answer),
        )


class LangGraphLLM(llm.LLM):
    """
    Custom LiveKit LLM plugin that wraps our LangGraph Orchestrator.
    LiveKit calls .chat() every time a user finishes speaking (EOU).
    """

    def __init__(self, orchestrator: AgentOrchestrator):
        super().__init__()
        self._orchestrator = orchestrator

    def chat(
        self,
        *,
        chat_ctx: llm.ChatContext,
        tools: list | None = None,
        conn_options=None,
        **kwargs,
    ) -> _LangGraphStream:
        from livekit.agents import DEFAULT_API_CONNECT_OPTIONS
        return _LangGraphStream(
            llm_instance=self,
            orchestrator=self._orchestrator,
            chat_ctx=chat_ctx,
            tools=tools or [],
            conn_options=conn_options or DEFAULT_API_CONNECT_OPTIONS,
        )


# ─────────────────────────────────────────────────────────────────────────────
# SECTION 4: Agent Assembly — Putting it all together
# ─────────────────────────────────────────────────────────────────────────────

def build_voice_agent() -> Agent:
    """
    Builds and returns the fully configured Nawaloka Hospital VoicePipelineAgent.

    Component startup order:
      1. LangGraph Orchestrator  (slow — loads vector stores & tools)
      2. Deepgram STT            (fast — API key only)
      3. ElevenLabs TTS          (fast — API key only)
      4. Silero VAD              (fast — downloads a small model once)
    """
    logger.info("━" * 60)
    logger.info("  🏥 Nawaloka Hospital Voice Agent — Starting Up")
    logger.info("━" * 60)

    # 1. Brain: LangGraph multi-agent orchestrator
    logger.info("[1/4] 🧠  Initializing LangGraph Orchestrator...")
    orchestrator = build_agent(enable_crm=True, enable_rag=True, enable_web=True)

    # 2. Ears: Deepgram STT
    logger.info("[2/4] 👂  Loading Deepgram STT (nova-2)...")
    stt = _build_stt()

    # 3. Mouth: ElevenLabs TTS
    logger.info("[3/4] 🎙️  Loading ElevenLabs TTS (Sarah)...")
    tts = _build_tts()

    # 4. Silence Detector: Silero VAD
    logger.info("[4/4] 🔇  Loading Silero VAD...")
    vad = silero.VAD.load()

    # Initial system instruction (LangGraph handles the real prompting internally)
    system_instruction = (
        "You are a friendly voice assistant for Nawaloka Hospital, Sri Lanka. "
        "Keep answers short and natural — you are speaking in real-time. "
        "Respond in the same language the user uses (Sinhala or English)."
    )

    # Assemble the pipeline
    agent = Agent(
        vad=vad,
        stt=stt,
        llm=LangGraphLLM(orchestrator),
        tts=tts,
        instructions=system_instruction,
        min_endpointing_delay=1.0,           # EOU: 1s of silence → trigger LLM
        allow_interruptions=True,            # User can barge-in while agent is speaking
    )

    # ─── Event Listeners (Full Turn-Taking State Machine) ─────────────────

    @agent.on("user_started_speaking")
    def on_user_started_speaking():
        """VAD detected audio energy — user opened their mouth."""
        logger.info("[EVENT] 🗣️   User started speaking")

    @agent.on("user_stopped_speaking")
    def on_user_stopped_speaking():
        """
        VAD detected silence for `turn_timeout` seconds.
        EOU is now triggered → STT will finalize → LLM will be called.
        """
        logger.info("[EVENT] 🤫   User stopped speaking  (EOU @ 1.0s silence)")

    @agent.on("user_speech_committed")
    def on_user_speech_committed(msg: llm.ChatMessage):
        """STT has finalized the full transcript. This text goes to LangGraph."""
        logger.info(f"[EVENT] 📝   Committed: \"{msg.content}\"")

    @agent.on("agent_started_speaking")
    def on_agent_started_speaking():
        """TTS audio is now streaming to the user's speaker."""
        logger.info("[EVENT] 🤖   Agent started speaking")

    @agent.on("agent_stopped_speaking")
    def on_agent_stopped_speaking():
        """TTS finished. Agent is back in listening mode."""
        logger.info("[EVENT] ✅   Agent finished speaking  → Listening...")

    @agent.on("agent_speech_interrupted")
    def on_agent_speech_interrupted():
        """
        User spoke while agent was talking (barge-in).
        LiveKit automatically cancels TTS and listens to the user.
        """
        logger.warning("[EVENT] ✋   Agent INTERRUPTED  → TTS cancelled, listening...")

    logger.info("━" * 60)
    logger.info("  ✅ Voice Agent ready. Waiting for participants...")
    logger.info("━" * 60)

    return agent
