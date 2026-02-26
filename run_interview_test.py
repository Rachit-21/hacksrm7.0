import os
import json
from google import genai
from google.genai import types
from fastapi.testclient import TestClient
from main import app
from dotenv import load_dotenv

load_dotenv()

client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

resume_text = """Rachit Singh Garia
Bageshwar, Uttarakhand | 8795256577 | rachitsinghgaria@gmail.com LinkedIn:
linkedin.com/in/rachit-garia | GitHub: github.com/Rachit21
Education
SRM University, AP
Bachelor of Technology in Computer Science and Engineering (2024 – Present)
Second Semester Undergraduate | CGPA: 9.1
Relevant Coursework
• Computer Networks
• Operating Systems
• Linux / Unix Systems
• Python Programming
• Web Development (HTML, CSS – Basics)
• Programming in C
Technical Skills
• Networking: OSI Model, TCP/IP Model, Subnetting, IP Addressing (Private/Public), DNS,
DHCP, Basic Network Troubleshooting
• Programming & Scripting: C (Academic knowledge), Python (Academic knowledge)
• Web Technologies: HTML, CSS (Basics)
• Tools & Platforms: Git, GitHub, Linux (Basic usage)
Achievements
• Participated in college-level Hackathons, demonstrating problem-solving ability, teamwork, and
technical implementation under time constraints."""

jd_text = """Role Overview
A Cybersecurity Analyst protects an organization’s systems, networks, and data from cyber threats. They monitor security events, investigate incidents, identify vulnerabilities, and implement defenses to prevent breaches.
Think of them as the security guard + investigator + prevention engineer for digital infrastructure.
🔧 Key Responsibilities
Threat Monitoring
Monitor network traffic, logs, and alerts using SIEM tools
Detect suspicious activity and potential attacks
Analyze malware, phishing attempts, and intrusion patterns
Incident Response
Investigate security breaches and contain threats
Perform root cause analysis
Document incidents and recovery steps
Vulnerability Management
Conduct security assessments and scans
Identify weaknesses in systems and applications
Recommend and implement fixes
Security Implementation
Configure firewalls, IDS/IPS, and endpoint protection
Enforce access control policies
Support secure system architecture
Compliance & Risk Management
Ensure systems follow security standards (ISO 27001, NIST, etc.)
Perform risk assessments
Maintain security documentation
🧠 Required Skills
Technical Skills
Networking fundamentals (TCP/IP, DNS, VPN, ports)
Operating systems (Windows, Linux)
Security tools (SIEM, firewall, IDS/IPS)
Basic scripting (Python, Bash, PowerShell)
Understanding of common attacks (SQL injection, phishing, DDoS)
Analytical Skills
Log analysis
Problem solving under pressure
Pattern recognition
Soft Skills
Attention to detail
Communication and reporting
Incident documentation
🎓 Typical Qualifications
Bachelor’s degree in Cybersecurity, IT, or Computer Science
Certifications (any of these help a lot):
CompTIA Security+
CEH
CISSP (for senior roles)
CySA+
🏢 Work Environment
Security Operations Center (SOC)
Enterprise IT teams
Cloud security teams
Incident response teams"""

print("1. Parsing JD into JSON format...")
jd_prompt = "Convert this job description text into JSON. The root object should have three keys: 'title' (string), 'overview' (string), and 'requirements' (array of strings). Do not include markdown code block syntax."
resp_jd = client.models.generate_content(
    model=model,
    contents=[jd_prompt, jd_text],
    config=types.GenerateContentConfig(response_mime_type="application/json")
)
jd_data = json.loads(resp_jd.text)
jd_data["id"] = "cybersecurity_analyst"

with open("jds/cybersecurity_analyst.json", "w", encoding="utf-8") as f:
    json.dump(jd_data, f, indent=4)
print("Saved parsed JD to jds/cybersecurity_analyst.json")

print("2. Parsing Resume into JSON format...")
resume_prompt = "Convert this resume text into JSON. Format: { 'name': string, 'summary': string, 'experience': array of objects { 'title': string, 'company': string, 'description': string }, 'skills': array of strings }. If a section is missing, use empty list/string."
resp_resume = client.models.generate_content(
    model=model,
    contents=[resume_prompt, resume_text],
    config=types.GenerateContentConfig(response_mime_type="application/json")
)
resume_data = json.loads(resp_resume.text)
print("Done parsing Resume.")

print("3. Generating Question from Interviewer Agent...")
test_client = TestClient(app)
payload = {
    "resume_data": resume_data,
    "jd_data": jd_data,
    "interview_state": {
        "questions_asked": [],
        "skills_covered": [],
        "gaps_detected": [],
        "introduction_completed": False
    }
}

response = test_client.post("/api/interview/next-question", json=payload)
if response.status_code == 200:
    q_data = response.json()
    print("\n===============================")
    print("      INTERVIEW QUESTION       ")
    print("===============================\n")
    print(q_data.get("question", "No question generated"))
    print("\n(Difficulty:", q_data.get("difficulty"), "| Focus:", q_data.get("focus_area"), ")\n")
    print("Raw output:")
    print(json.dumps(q_data, indent=2))
else:
    print("Error:", response.text)
