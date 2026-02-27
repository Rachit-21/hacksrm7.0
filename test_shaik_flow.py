import requests
import json
import os

BASE_URL = "http://localhost:8000/api"

def run_test():
    print("=== 1. Uploading Resume ===")
    resume_path = "D:/ai-mock-interview/shaik_resume.pdf"
    
    if not os.path.exists(resume_path):
        print(f"Error: Could not find {resume_path}")
        return

    with open(resume_path, "rb") as f:
        files = {"file": (os.path.basename(resume_path), f, "application/pdf")}
        response = requests.post(f"{BASE_URL}/upload-resume", files=files)
        
    if response.status_code != 200:
        print(f"Failed to upload resume. Status: {response.status_code}")
        print(response.text)
        return
        
    resume_data = response.json()
    print("Success! Parsed Resume JSON:")
    print(json.dumps(resume_data, indent=2))
    
    print("\n=== 2. Fetching Job Description ===")
    role_id = "cybersecurity_analyst"
    response = requests.get(f"{BASE_URL}/roles/{role_id}")
    if response.status_code != 200:
        print(f"Failed to fetch JD. Status: {response.status_code}")
        return
        
    jd_data = response.json()
    print("Success! Fetched JD Data.")
    
    print("\n=== 3. Asking First Interview Question ===")
    interview_state = {
        "questions_asked": [],
        "skills_covered": [],
        "gaps_detected": [],
        "introduction_completed": False
    }
    
    payload = {
        "resume_data": resume_data,
        "jd_data": jd_data,
        "interview_state": interview_state
    }
    
    response = requests.post(f"{BASE_URL}/interview/next-question", json=payload)
    if response.status_code != 200:
        print(f"Failed to generate question. Status: {response.status_code}")
        print(response.text)
        return
        
    question_data = response.json()
    print("\n-----------------------------------------------------------")
    print(f"AI Q: {question_data.get('question')}")
    print(f"[Focus Area: {question_data.get('focus_area')} | Difficulty: {question_data.get('difficulty')}]")
    print(f"[Expected Signals: {', '.join(question_data.get('expected_signal', []))}]")
    print("-----------------------------------------------------------")

if __name__ == "__main__":
    run_test()
