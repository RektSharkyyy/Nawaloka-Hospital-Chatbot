import logging
from livekit.plugins import openai

logger = logging.getLogger("voice-agent.tts")

def get_tts():
    """
    Returns the Text-to-Speech (TTS) plugin instance.
    This is the "mouth" of the agent that converts text responses into audio.
    """
    logger.info("Initializing OpenAI TTS...")
    
    # We use OpenAI's TTS here. 
    # Available OpenAI voices: alloy, echo, fable, onyx, nova, shimmer
    # 'nova' is a very clear and energetic female voice.
    tts = openai.TTS(
        model="tts-1",
        voice="nova" 
    )
    
    # Note on Sinhala: OpenAI TTS can attempt to read Sinhala text, but it might sound
    # a bit like a foreigner reading it. If you need highly native Sinhala pronunciation 
    # in the future, you might want to switch to Google TTS (livekit-plugins-google) 
    # or a custom Sinhala TTS service.
    
    return tts
