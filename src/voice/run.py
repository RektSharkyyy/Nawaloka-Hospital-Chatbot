import asyncio
import logging
from livekit.agents import AutoSubscribe, JobContext, WorkerOptions, cli
from dotenv import load_dotenv

load_dotenv()
logger = logging.getLogger("voice-agent")

async def entrypoint(ctx: JobContext):
    logger.info("Voice Agent Worker is starting...")
    
    # Connect to the LiveKit room
    # We only subscribe to audio since this is a voice bot
    await ctx.connect(auto_subscribe=AutoSubscribe.AUDIO_ONLY)
    logger.info(f"Connected to room: {ctx.room.name}")
    
    logger.info("Agent is online and waiting for participants...")

if __name__ == "__main__":
    # cli.run_app handles loading LIVEKIT_URL, LIVEKIT_API_KEY, and LIVEKIT_API_SECRET
    # from the environment (.env) and registering the worker with the server.
    cli.run_app(WorkerOptions(entrypoint_fnc=entrypoint))
