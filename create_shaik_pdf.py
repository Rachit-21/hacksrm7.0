from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import letter
import sys

def create_resume(text_content, filename):
    c = canvas.Canvas(filename, pagesize=letter)
    width, height = letter
    y_position = height - 50
    
    # Split by newlines and add to PDF
    lines = text_content.split('\n')
    for line in lines:
        if y_position < 50: # Page break logic just in case
            c.showPage()
            y_position = height - 50
            
        c.drawString(50, y_position, line.strip())
        y_position -= 15
        
    c.save()

if __name__ == "__main__":
    resume_text = """Shaik Mohammed Arshadulla
shaikmohammedarshadulla@gmail.com | +91 7989053744
GitHub | Linkedin

Projects
Landregistry : Blockchain-Based Land Management System
Developed a secure blockchain-based land registry that replaces traditional paper records with immutable smart contracts.
Implemented administrative interfaces for authorized officers.
Built a user-friendly React UI with debug tooling for clear visualization.
Tech Stack: Solidity, React, Ethers.js, Blockchain, Tailwind CSS

Deadmanswitch : Decentralized Crypto Inheritance DApp
Designed a decentralized Dead Man’s Switch locking crypto assets.
Added fallback beneficiary logic.
Built a Python “Watchtower” service.
Created an immersive 3D React frontend using React Three Fiber.
Tech Stack: Solidity, React, React Three Fiber, Python, Web3, Tailwind CSS

Escrow : Decentralized Escrow DApp
Built a decentralized escrow application that secures buyer funds.
Implemented an escrow state machine workflow.
Developed modern UI using Next.js.
Integrated smart contracts written in Solidity.
Tech Stack: Next.js, Solidity, Ethers.js, React, Tailwind CSS, Foundry

Education
08/2025– Present B.Tech in Computer Science & Engineering at SRM University, AP SGPA: 9.56

Positions of Responsibility
Associate- Next Tech Lab | 12/2025– Present
Member at Next Tech Lab participating in multiple hackathons.

Achievements
Special Mention Award (Solo Participant) | Just a Hackathon by Foss United [02-2026]
Awarded special recognition for solo-developing a decentralized Dead Man’s Switch (dApp).
Engineered a password-protected Solidity smart contract.
Developed a Python ”Watchtower” monitoring service using Web3.py.
Built an immersive 3D frontend interface using React Three Fiber.

Skills
Programming Languages: C, Python, JavaScript, Solidity
Frontend: HTML, CSS, JavaScript
Backend: Solidity
Developer Tools: Git, GitHub, GitHub Actions, VS Code, Foundry, Remix"""
    
    create_resume(resume_text, "D:/ai-mock-interview/shaik_resume.pdf")
    print("PDF generated successfully.")
