import requests
import json
import os
import sys

BASE_URL = "http://localhost:8000/api"
STATE_FILE = "d:/ai-mock-interview/chat_interview_state_optimized.json"

def main():
    if len(sys.argv) > 1:
        # We have an answer to process
        user_answer = sys.argv[1]
        
        if not os.path.exists(STATE_FILE):
            print("Error: No active interview state found.")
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
        
        # Hardcoded Resume Data to save API Quota
        resume_data = {
          "name": "Shaik Mohammed Arshadulla",
          "summary": "",
          "skills": ["C", "Python", "JavaScript", "Solidity", "HTML", "CSS", "Git", "GitHub", "Foundry", "Remix"],
          "experience": [
            {
              "title": "Decentralized Dead Man's Switch Developer",
              "company": "Special Mention Award",
              "description": "Solo-developed a dApp for crypto inheritance using Solidity, Python Web3, and React Three Fiber."
            }
          ]
        }
        
        # Hardcoded JD Data to save API Quota
        jd_data = {
           "title": "Cybersecurity Analyst",
           "requirements": [
               "Monitor network traffic, logs, and alerts",
               "Investigate security breaches",
               "Basic scripting (Python, Bash)",
               "Understanding of common attacks"
           ]
        }
        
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
    
    response = requests.post(f"{BASE_URL}/interview/next-question", json=payload)
    if response.status_code != 200:
        print(f"Error {response.status_code}: {response.text}")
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
        
    # Print only the question logic
    print(json.dumps(question_data))

if __name__ == "__main__":
    main()
