from flask import Flask, request, send_from_directory
from twilio.twiml.messaging_response import MessagingResponse
from twilio.twiml.voice_response import VoiceResponse
from twilio.rest import Client
import openai
import elevenlabs
import requests
import os
import uuid
import sqlite3

app = Flask(__name__)

# Load environment variables
openai.api_key = os.getenv('OPENAI_API_KEY')
elevenlabs.set_api_key(os.getenv('ELEVENLABS_API_KEY'))
twilio_sid = os.getenv('TWILIO_ACCOUNT_SID')
twilio_token = os.getenv('TWILIO_AUTH_TOKEN')
twilio_number = os.getenv('TWILIO_PHONE_NUMBER')
client = Client(twilio_sid, twilio_token)

# SQLite setup
conn = sqlite3.connect('database.db', check_same_thread=False)
c = conn.cursor()
c.execute('''CREATE TABLE IF NOT EXISTS leads
             (id INTEGER PRIMARY KEY, name TEXT, phone TEXT, service TEXT, appointment TEXT)''')
conn.commit()

@app.route('/sms', methods=['POST'])
def sms_reply():
    incoming_msg = request.form.get('Body')
    from_number = request.form.get('From')
    
    # Simple AI response
    response = openai.ChatCompletion.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": incoming_msg}]
    )
    reply_text = response['choices'][0]['message']['content']
    
    resp = MessagingResponse()
    resp.message(reply_text)
    return str(resp)

@app.route('/voice', methods=['POST'])
def voice():
    resp = VoiceResponse()
    resp.say("Hi! We're sorry we missed your call. Please leave a message after the beep.")
    resp.record(max_length=60, transcribe=False, action="/recording", play_beep=True)
    return str(resp)

@app.route('/recording', methods=['POST'])
def recording():
    recording_url = request.form['RecordingUrl']
    caller_number = request.form['From']
    
    # Download recording
    audio_file = f"recordings/{uuid.uuid4()}.wav"
    r = requests.get(recording_url)
    with open(audio_file, 'wb') as f:
        f.write(r.content)
    
    # Convert voicemail to text
    with open(audio_file, 'rb') as audio:
        transcript = openai.Audio.transcriptions.create(
            model="whisper-1",
            file=audio
        )
    text_message = transcript['text']
    
    # AI follow-up SMS
    ai_response = openai.ChatCompletion.create(
        model="gpt-4o-mini",
        messages=[{"role": "user", "content": f"Convert this voicemail to a polite SMS follow-up:\n{text_message}"}]
    )
    reply_text = ai_response['choices'][0]['message']['content']
    
    client.messages.create(
        body=reply_text,
        from_=twilio_number,
        to=caller_number
    )
    
    return "OK", 200

@app.route('/static/<path:filename>')
def serve_audio(filename):
    return send_from_directory('static', filename)

if __name__ == "__main__":
    app.run(debug=True)
