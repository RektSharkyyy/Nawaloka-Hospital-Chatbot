import asyncio
import logging
from dotenv import load_dotenv

from livekit.agents import AutoSubscribe, JobContext, WorkerOptions, cli
from voice.pipeline import build_voice_agent

load_dotenv()
logger = logging.getLogger("voice-agent")

async def entrypoint(ctx: JobContext):
    logger.info("Voice Agent Worker is starting...")
    
    # Connect to the LiveKit room (Subscribe to user's microphone only)
    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
    logger.info(f"Connected to room: {ctx.room.name}")
    
    # Build the agent from our separated pipeline file
    agent = build_voice_agent()

    # Start the Agent and greet the user
    agent.start(ctx.room)
    logger.info("Agent started and waiting for participants...")
    
    # Wait for 1 second to make sure connection is stable before talking
    await asyncio.sleep(1)
    await agent.say(
        "Ayubowan! I am the Nawaloka Hospital Voice Assistant. How can I help you today?", 
        allow_interruptions=True
    )

if __name__ == "__main__":
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))
