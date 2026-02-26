import os
import json
from google import genai
from google.genai import types
from fastapi.testclient import TestClient
from main import app
from dotenv import load_dotenv

load_dotenv()

with open("sample_resume.json") as f:
    pass # we won't use this one

# 1. Load the data we already parsed
print("Loading parsing data...")
with open("jds/cybersecurity_analyst.json") as f:
    jd_data = json.load(f)

# The resume data we got earlier
resume_data = {
  "name": "Rachit Singh Garia",
  "summary": "",
  "experience": [],
  "skills": [
    "Computer Networks",
    "Operating Systems",
    "Linux",
    "Unix Systems",
    "Python Programming",
    "Web Development",
    "HTML",
    "CSS",
    "Programming in C",
    "OSI Model",
    "TCP/IP Model",
    "Subnetting",
    "IP Addressing (Private/Public)",
    "DNS",
    "DHCP",
    "Basic Network Troubleshooting",
    "Git",
    "GitHub"
  ]
}

# 2. Update the interview state with your response
print("Processing your response & Updating state...")

user_response = """Hi, I’m Rachit Singh Garia. I’m passionate about cybersecurity, AI systems, and building practical tech solutions that solve real problems.
Right now, I’m actively exploring areas like network security, OWASP vulnerabilities, cloud security, and system protection strategies. I enjoy understanding not just how systems work, but how they fail — and more importantly, how to defend them.
Recently, I’ve been working on an idea to build an AI-powered interview platform similar to a technical interviewing environment, but with advanced capabilities like behavior analysis and cheating detection. That project reflects my interest in combining artificial intelligence with security and real-world applications.
I’m also comfortable working with technologies like Python, NLP tools such as spaCy, and concepts around automation, data analysis, and system monitoring. I like breaking down complex technical ideas into clear, practical implementations — whether that’s parsing data, analyzing threats, or designing secure workflows.
What drives me most is curiosity. I enjoy learning by building, experimenting, and asking how systems can be made smarter and more secure. My goal is to grow into a cybersecurity professional who can design resilient systems and proactively defend against modern threats.
I’m always looking for opportunities to apply what I learn, collaborate on meaningful projects, and continue developing both my technical and problem-solving skills.
Thank you."""

# We're manually tracking what the AI asked in the previous turn
previous_question = {
  "question_id": 1,
  "question": "Can you please introduce yourself and briefly walk me through your background?",
  "difficulty": "easy",
  "focus_area": "concept"
}

# The Interview State that will guide the NEXT question.
interview_state = {
    "questions_asked": [previous_question],
    "skills_covered": ["Introduction", "General Background"],
    "gaps_detected": [], # nothing obvious yet
    "introduction_completed": True,
    "last_candidate_response": user_response 
}

# 3. Request the NEXT question from the API
print("Requesting next question from the AI Interviewer...")
test_client = TestClient(app)
payload = {
    "resume_data": resume_data,
    "jd_data": jd_data,
    "interview_state": interview_state
}

response = test_client.post("/api/interview/next-question", json=payload)
if response.status_code == 200:
    q_data = response.json()
    print("\n===============================")
    print("      INTERVIEW QUESTION 2      ")
    print("===============================\n")
    print(q_data.get("question", "No question generated"))
    print("\n(Difficulty:", q_data.get("difficulty"), "| Focus:", q_data.get("focus_area"), ")\n")
    print("Raw output:")
    print(json.dumps(q_data, indent=2))
else:
    print("Error:", response.text)
