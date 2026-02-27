import requests
import json
import os
import sys

BASE_URL = "http://localhost:8000/api"
STATE_FILE = "d:/ai-mock-interview/chat_interview_state.json"
RESUME_PATH = "d:/ai-mock-interview/shaik_resume.pdf"
ROLE_ID = "cybersecurity_analyst"

def main():
    if len(sys.argv) > 1:
        # We have an answer to process
        user_answer = sys.argv[1]
        
        if not os.path.exists(STATE_FILE):
            print("Error: No active interview state found. Please restart the interview.")
            return
            
        with open(STATE_FILE, "r") as f:
            data = json.load(f)
            
        resume_data = data["resume_data"]
        jd_data = data["jd_data"]
        interview_state = data["interview_state"]
        last_question_data = data["last_question_data"]
        
        # Update state with user answer
        interview_state["questions_asked"].append(last_question_data)
        interview_state["skills_covered"].append(last_question_data.get("focus_area", ""))
        interview_state["last_candidate_response"] = user_answer
        interview_state["introduction_completed"] = True
        
    else:
        # Start a new interview
        print("Starting new interview...", file=sys.stderr)
        
        # 1. Upload Resume
        if not os.path.exists(RESUME_PATH):
            print(f"Error: Could not find {RESUME_PATH}")
            return

        with open(RESUME_PATH, "rb") as f:
            files = {"file": (os.path.basename(RESUME_PATH), f, "application/pdf")}
            response = requests.post(f"{BASE_URL}/upload-resume", files=files)
            
        if response.status_code != 200:
            print(f"Failed to upload resume. Status: {response.status_code}, {response.text}")
            return
            
        resume_data = response.json()
        print("Resume parsed successfully.", file=sys.stderr)
        
        # 2. Fetch JD
        response = requests.get(f"{BASE_URL}/roles/{ROLE_ID}")
        if response.status_code != 200:
            print(f"Failed to fetch JD. Status: {response.status_code}, {response.text}")
            return
            
        jd_data = response.json()
        print("JD fetched successfully.", file=sys.stderr)
        
        # Initialize State
        interview_state = {
            "questions_asked": [],
            "skills_covered": [],
            "gaps_detected": [],
            "introduction_completed": False
        }

    # Generate Next Question
    payload = {
        "resume_data": resume_data,
        "jd_data": jd_data,
        "interview_state": interview_state
    }
    
    print("Generating next question...", file=sys.stderr)
    response = requests.post(f"{BASE_URL}/interview/next-question", json=payload)
    if response.status_code != 200:
        print(f"Failed to generate question. Status: {response.status_code}, {response.text}")
        return
        
    question_data = response.json()
    
    # Save State
    with open(STATE_FILE, "w") as f:
        json.dump({
            "resume_data": resume_data,
            "jd_data": jd_data,
            "interview_state": interview_state,
            "last_question_data": question_data
        }, f, indent=2)
        
    # Print only the question for the AI to read
    print(json.dumps(question_data))

if __name__ == "__main__":
    main()
