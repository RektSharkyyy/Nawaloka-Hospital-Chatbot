import asyncio
import wave
import sys
import os
from dotenv import load_dotenv

# Add the src directory to the path so we can import our voice modules
sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'src')))

from voice.tts import get_tts

load_dotenv()

async def run_test():
    print("1. Initializing OpenAI TTS...")
    tts = get_tts()
    
    # The text we want to test
    text_to_speak = "ආයුබෝවන්, මම නවලෝක රෝහලෙන්. ඔබට අද කොහොමද?"
    print(f"2. Synthesizing text: '{text_to_speak}'")
    
    # .synthesize() returns a stream of audio frames
    audio_stream = tts.synthesize(text_to_speak)
    
    pcm_data = []
    sample_rate = 24000 # Default fallback
    num_channels = 1
    
    print("3. Receiving audio frames from OpenAI...")
    async for event in audio_stream:
        if hasattr(event, 'frame'):
            frame = event.frame
            # Collect the raw PCM bytes
            pcm_data.append(frame.data.tobytes())
            # Capture the format details directly from the frame
            sample_rate = frame.sample_rate
            num_channels = frame.num_channels

    output_filename = "tts_test_output.wav"
    print(f"4. Saving audio to {output_filename}...")
    
    # Write the raw PCM data to a standard WAV file
    with wave.open(output_filename, "wb") as wav_file:
        wav_file.setnchannels(num_channels)
        wav_file.setsampwidth(2)  # 16-bit PCM = 2 bytes per sample
        wav_file.setframerate(sample_rate)
        wav_file.writeframes(b"".join(pcm_data))
        
    print(f"\n✅ Success! Audio saved to '{output_filename}' in your current folder.")
    print("You can now play this file to check the Sinhala pronunciation.")

if __name__ == "__main__":
    asyncio.run(run_test())
