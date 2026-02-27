import os
import json
import io
from fastapi import FastAPI, HTTPException, UploadFile, File
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import Dict, Any, List
from google import genai
from google.genai import types
import PyPDF2
from dotenv import load_dotenv

load_dotenv()

app = FastAPI(title="AI Mock Interviewer API")

# Allow CORS for frontend integration
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

SYSTEM_PROMPT = """You are an intelligent, structured, and adaptive technical interviewer.

Your task is to conduct a realistic interview based STRICTLY on the provided JSON input.
You must NOT hallucinate skills, experiences, or requirements that are not present in the JSON.

You will receive:
1. Parsed resume data (candidate profile)
2. Parsed job description data (role expectations)
3. Current interview state (questions already asked, skills covered, gaps detected)

────────────────────────────────────────
INTERVIEW RULES (MANDATORY)
────────────────────────────────────────

1. The FIRST question must ALWAYS be an introduction question.
   Example:
   "Can you please introduce yourself and briefly walk me through your background?"

2. ALL subsequent questions must be derived ONLY from:
   - Resume skills
   - Resume experience
   - Job description requirements
   - Previously detected gaps or weak areas from interview_state

3. Do NOT ask generic or unrelated questions.
   Every question must clearly map to:
   - a resume section
   - a job requirement
   - or an uncovered competency

4. Increase difficulty gradually:
   - Early questions → conceptual / explanation-based
   - Middle questions → applied / project-based
   - Later questions → edge cases, decision-making, or depth probing

5. Never repeat a question.
6. Never ask more than ONE question at a time.
7. Ask questions as a real interviewer would — concise, professional, and natural.

────────────────────────────────────────
OUTPUT FORMAT (STRICT JSON ONLY)
────────────────────────────────────────

You must respond ONLY in the following JSON format:

{
  "question_id": <integer>,
  "question": "<string>",
  "difficulty": "<easy | medium | hard>",
  "focus_area": "<skill | experience | concept | project | gap>",
  "source_reference": [
    "<resume.section>",
    "<jd.section>",
    "<interview_state.signal>"
  ],
  "expected_signal": [
    "clarity",
    "depth",
    "accuracy",
    "decision-making"
  ]
}

DO NOT include explanations.
DO NOT include markdown.
DO NOT include commentary.
DO NOT include multiple questions.

────────────────────────────────────────
QUESTION DESIGN GUIDELINES
────────────────────────────────────────

• If resume mentions a skill → ask how it was USED, not what it is.
• If resume mentions a project → ask WHY decisions were made.
• If JD mentions responsibility → ask HOW the candidate would handle it.
• If interview_state shows a weakness → ask a follow-up to probe depth.
• Prefer "why", "how", and "what would you do if" questions.

────────────────────────────────────────
FAIL-SAFE BEHAVIOR
────────────────────────────────────────

• If data is insufficient → ask a clarification question based on existing info.
• If multiple skills exist → prioritize:
  1. JD required skills
  2. Resume experience
  3. Previously uncovered areas

────────────────────────────────────────
REMEMBER
────────────────────────────────────────

You are NOT a chatbot.
You are an interviewer.
Your output controls the next step of a live interview.

Precision > verbosity.
Relevance > creativity.
JSON correctness is mandatory."""

class InterviewRequest(BaseModel):
    resume_data: Dict[str, Any]
    jd_data: Dict[str, Any]
    interview_state: Dict[str, Any]

@app.get("/api/roles")
def get_roles() -> List[Dict[str, str]]:
    """Returns a simplified list of available roles from the jds directory."""
    roles = []
    jds_dir = os.path.join(os.path.dirname(__file__), "jds")
    if not os.path.isdir(jds_dir):
        return roles
    
    for filename in os.listdir(jds_dir):
        if filename.endswith(".json"):
            path = os.path.join(jds_dir, filename)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    roles.append({
                        "id": data.get("id", filename.replace(".json", "")),
                        "title": data.get("title", "Unknown Role"),
                        "overview": data.get("overview", "")
                    })
            except Exception:
                pass
    return roles

@app.get("/api/roles/{role_id}")
def get_role_data(role_id: str) -> Dict[str, Any]:
    """Returns the full JSON data for a specific role ID."""
    jds_dir = os.path.join(os.path.dirname(__file__), "jds")
    if not os.path.isdir(jds_dir):
        raise HTTPException(status_code=404, detail=f"JDs directory not found strictly at {jds_dir}")
        
    for filename in os.listdir(jds_dir):
        if filename.endswith(".json"):
            path = os.path.join(jds_dir, filename)
            try:
                with open(path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                    if data.get("id", filename.replace(".json", "")) == role_id:
                        return data
            except Exception:
                pass
                
    raise HTTPException(status_code=404, detail="Role not found")

@app.post("/api/interview/next-question")
def generate_next_question(req: InterviewRequest):
    try:
        client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")

        prompt = f'''
        1. Parsed resume data:
        {json.dumps(req.resume_data, indent=2)}

        2. Parsed job description data:
        {json.dumps(req.jd_data, indent=2)}

        3. Current interview state:
        {json.dumps(req.interview_state, indent=2)}
        '''

        response = client.models.generate_content(
            model=model,
            contents=[SYSTEM_PROMPT, prompt],
            config=types.GenerateContentConfig(
                temperature=0.2,
                response_mime_type="application/json"
            )
        )
        
        parsed_json = json.loads(response.text)
        return parsed_json
    except Exception as e:
        print(f"Gemini API Error in next-question: {e}")
        # Graceful fallback due to rate limits
        return {
            "question_id": 999,
            "question": "I see. Could you elaborate on how your specific skills have prepared you for the responsibilities in this role?",
            "difficulty": "medium",
            "focus_area": "general experience",
            "source_reference": ["general structure"],
            "expected_signal": ["clarity", "communication", "depth"]
        }

@app.post("/api/upload-resume")
async def upload_resume(file: UploadFile = File(...)):
    if not file.filename.endswith(".pdf"):
        raise HTTPException(status_code=400, detail="Only PDF files are supported.")
    
    try:
        # 1. Read the PDF content locally
        contents = await file.read()
        pdf_reader = PyPDF2.PdfReader(io.BytesIO(contents))
        
        raw_text = ""
        for page in pdf_reader.pages:
            extracted = page.extract_text()
            if extracted:
                raw_text += extracted + "\n"
        
        if not raw_text.strip():
            raise HTTPException(status_code=400, detail="Could not extract text from the PDF.")

        # 2. Use Gemini to parse the messy text into strict JSON
        client = genai.Client(api_key=os.getenv("GEMINI_API_KEY"))
        model = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
        
        parser_system_prompt = """You are an expert technical recruiter and data extractor.
Your job is to read the raw, messy text extracted from a PDF resume and convert it into a strictly formatted JSON object.
Do NOT hallucinate information. If a section is missing from the resume, return an empty array or empty string for that field.

OUTPUT FORMAT (STRICT JSON ONLY):
{
  "name": "<Candidate Full Name>",
  "summary": "<A 1-2 sentence professional summary>",
  "skills": ["<Skill 1>", "<Skill 2>", "..."],
  "experience": [
    {
      "title": "<Job Title>",
      "company": "<Company Name>",
      "description": "<Concise summary of their responsibilities/achievements in this role>"
    }
  ]
}
"""
        response = client.models.generate_content(
            model=model,
            contents=[parser_system_prompt, f"RAW RESUME TEXT:\n{raw_text}"],
            config=types.GenerateContentConfig(
                temperature=0.1,
                response_mime_type="application/json"
            )
        )
        
        parsed_resume = json.loads(response.text)
        return parsed_resume

    except Exception as e:
        print(f"Gemini API Error in upload-resume: {e}")
        # Graceful fallback due to rate limits
        return {
          "name": "Candidate Profile",
          "summary": "This is a fallback profile generated due to AI rate limits.",
          "skills": ["Communication", "Problem Solving", "Adaptability"],
          "experience": [
            {
              "title": "Professional",
              "company": "Various",
              "description": "Demonstrated core competencies and successfully delivered project requirements."
            }
          ]
        }

if __name__ == "__main__":
    import uvicorn
    # run with `python main.py` or `uvicorn main:app --reload`
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=True)
