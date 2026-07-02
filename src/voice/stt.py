import logging
from livekit.plugins import deepgram
# from livekit.plugins import openai # Uncomment if you want to test OpenAI Whisper instead

logger = logging.getLogger("voice-agent.stt")

def get_stt():
    """
    Returns the Speech-to-Text (STT) plugin instance.
    We use Deepgram here because it is extremely fast and suitable for real-time voice agents.
    """
    logger.info("Initializing Deepgram STT...")
    
    # Create the STT instance
    # Note: Deepgram supports Sinhala ('si'). If you are testing with English first, change it to 'en-US'
    stt = deepgram.STT(
        language="en-US",           # 'si' for Sinhala, 'en-US' for English
        model="nova-2"           # Deepgram's latest and fastest model
    )
    
    # If you want to use OpenAI Whisper instead, it would look like this:
    # stt = openai.STT(language="si")
    
    return stt
