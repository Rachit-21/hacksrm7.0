import requests
from reportlab.pdfgen import canvas

PDF_FILE = "dummy_resume.pdf"

print(f"Creating {PDF_FILE}...")
c = canvas.Canvas(PDF_FILE)
c.drawString(100, 800, "John Doe")
c.drawString(100, 780, "A passionate software engineer with 5 years of experience.")
c.drawString(100, 750, "Skills: Python, React, AWS, Docker")
c.drawString(100, 720, "Experience: Software Developer at TechCorp")
c.drawString(100, 700, "- Built scalable microservices.")
c.save()
print("Saved PDF.")

print("Uploading to API...")
with open(PDF_FILE, "rb") as f:
    files = {"file": (PDF_FILE, f, "application/pdf")}
    response = requests.post("http://localhost:8000/api/upload-resume", files=files)

print(f"Status: {response.status_code}")
if response.status_code == 200:
    import json
    print(json.dumps(response.json(), indent=2))
else:
    print(response.text)
