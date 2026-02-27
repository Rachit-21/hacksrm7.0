import json
from fastapi.testclient import TestClient
from main import app

client = TestClient(app)

with open("sample_resume.json") as f:
    resume_data = json.load(f)

with open("sample_jd.json") as f:
    jd_data = json.load(f)

# The prompt asks for an introductory question FIRST.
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

print("Sending request to /api/interview/next-question...")
response = client.post("/api/interview/next-question", json=payload)
print(f"Status Code: {response.status_code}")
if response.status_code == 200:
    print(json.dumps(response.json(), indent=2))
else:
    print(response.text)
