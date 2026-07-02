"""
run.py
======
LiveKit Worker entry point for the Nawaloka Hospital Voice Agent.

Start the worker:
  $env:PYTHONPATH="src"
  python src/voice/run.py dev

livekit-agents v1.6 API:
  - Agent      : defines the agent's personality, STT, LLM, TTS, VAD
  - AgentSession: the runtime that actually runs the conversation loop
"""

import logging
from dotenv import load_dotenv

from livekit.agents import AgentSession, AutoSubscribe, JobContext, WorkerOptions, cli
from voice.agent import build_voice_agent

load_dotenv()
logger = logging.getLogger("voice-agent")


async def entrypoint(ctx: JobContext):
    logger.info("━" * 50)
    logger.info("  📞 New session received — connecting to room...")
    logger.info("━" * 50)

    # Connect to the LiveKit room (audio only — no video needed)
    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
    logger.info(f"  ✅ Connected to room: {ctx.room.name}")

    # Build the fully configured Agent (STT + LLM + TTS + VAD + Events)
    agent = build_voice_agent()

    # AgentSession is the v1.6 runtime that manages the conversation loop
    session = AgentSession()
    await session.start(agent=agent, room=ctx.room)
    logger.info("  ✅ AgentSession started — waiting for user to speak...")

    # Send an opening greeting once the session is live
    await session.generate_reply(
        instructions=(
            "Greet the user warmly in English. Say: "
            "'Ayubowan! I'm the Nawaloka Hospital Voice Assistant. "
            "How can I help you today?'"
        )
    )


if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))
