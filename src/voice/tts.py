import logging
from livekit.plugins import elevenlabs

logger = logging.getLogger("voice-agent.tts")

def get_tts():
    """
    Returns the Text-to-Speech (TTS) plugin instance.
    This is the "mouth" of the agent that converts text responses into audio.
    """
    logger.info("Initializing ElevenLabs TTS...")
    
    # We use ElevenLabs TTS here for better Sinhala pronunciation.
    # The 'eleven_multilingual_v2' model natively supports Sinhala.
    tts = elevenlabs.TTS(
        model="eleven_multilingual_v2"
    )
    
    return tts
