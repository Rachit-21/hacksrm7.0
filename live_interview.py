import os
import json
import uuid
from pathlib import Path

# Add the voice module to path so we can import its internals
import sys
sys.path.append(os.path.join(os.path.dirname(__file__), "voice"))

from fastapi.testclient import TestClient
from main import app
from voice.modules.speak import speak
from voice.modules.listen import record
from voice.modules.speech_to_text import transcribe
from dotenv import load_dotenv

load_dotenv()

def run_live_interview():
    print("======================================================")
    print("      LIVE AI MOCK INTERVIEW STARTING...              ")
    print("======================================================")
    
    # 1. Load Data
    with open("jds/cybersecurity_analyst.json") as f:
        jd_data = json.load(f)

    resume_data = {
        "name": "Rachit Singh Garia",
        "summary": "Second Semester Undergraduate at SRM University, AP, pursuing B.Tech in CSE.",
        "experience": [],
        "skills": [
            "Computer Networks",
            "Operating Systems",
            "Linux / Unix Systems",
            "Python Programming",
            "Web Development (HTML, CSS)",
            "Programming in C",
            "Networking: OSI Model, TCP/IP Model, Subnetting, IP Addressing (Private/Public), DNS, DHCP, Basic Network Troubleshooting",
            "Git, GitHub"
        ]
    }

    # 2. Init State
    interview_state = {
        "questions_asked": [],
        "skills_covered": [],
        "gaps_detected": [],
        "introduction_completed": False
    }

    test_client = TestClient(app)
    session_id = str(uuid.uuid4())
    session_dir = Path("voice/sessions") / session_id
    session_dir.mkdir(parents=True, exist_ok=True)
    
    print(f"\n[System] Session ID: {session_id}")
    speak("Welcome to your AI mock interview. I will ask you several questions. Please speak your answer clearly after the beep. Let's begin.")

    question_num = 1
    max_questions = 3

    while question_num <= max_questions:
        print(f"\n--- Generating Question {question_num} ---")
        
        payload = {
            "resume_data": resume_data,
            "jd_data": jd_data,
            "interview_state": interview_state
        }
        
        response = test_client.post("/api/interview/next-question", json=payload)
        
        if response.status_code != 200:
            print(f"Error generating question: {response.text}")
            break
            
        q_data = response.json()
        question_text = q_data.get("question", "Could you tell me more about your experience?")
        
        print(f"\n[AI Interviewer]: {question_text}")
        print(f"(Expected Signals: {', '.join(q_data.get('expected_signal', []))})")
        
        # 3. TTS: Speak the question
        speak(question_text, verbose=False)
        
        # 4. Listen: Record the response
        wav_path = session_dir / f"q{question_num}_raw.wav"
        
        # Adding a small beep trick by printing, though python 'print("\a")' can beep
        print("\a") 
        audio_result = record(
            output_path=wav_path,
            max_seconds=5.0,
            silence_limit=2.0,
            initial_silence_limit=3.0,
            verbose=True
        )
        
        # 5. STT: Transcribe
        transcript = transcribe(wav_path, verbose=True)
        
        if not transcript.strip():
            print("\n[System] No speech detected. Moving to next question to avoid stalling.")
            transcript = "(No answer provided / Silence)"
        else:
            print(f"\n[Candidate]: {transcript}")
            
        # 6. Update State
        interview_state["questions_asked"].append(q_data)
        interview_state["skills_covered"].append(q_data.get("focus_area", ""))
        interview_state["last_candidate_response"] = transcript
        interview_state["introduction_completed"] = True
        
        question_num += 1

    print("\n======================================================")
    print("      INTERVIEW COMPLETE                              ")
    print("======================================================")
    speak("Thank you for your time. The interview is now complete.")

if __name__ == "__main__":
    run_live_interview()
