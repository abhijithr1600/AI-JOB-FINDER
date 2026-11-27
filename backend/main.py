
import os
import smtplib
from email.message import EmailMessage

from fastapi import FastAPI, UploadFile, File, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv
from ddgs import DDGS
from pypdf import PdfReader
from langchain_ollama import ChatOllama

from database import get_connection, initialize_database

# Configuration
load_dotenv()

app = FastAPI(title="AI Job Finder API")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["*"],
    allow_headers=["*"],
)

initialize_database()

UPLOAD_DIR = "uploads"
os.makedirs(UPLOAD_DIR, exist_ok=True)

# Ollama LLM
llm = ChatOllama(
    model="tinyllama:latest",
    temperature=0.2
)

# CV information for this single-user prototype
cv_text = ""
cv_path = ""


# Request models
class JobSearchRequest(BaseModel):
    job_title: str
    skills: str
    location: str


class DraftRequest(BaseModel):
    job_id: int
    recruiter_email: str = ""


class EditDraftRequest(BaseModel):
    recruiter_email: str
    subject: str
    email_body: str


# Helper function
def generate_ai_response(prompt):
    try:
        response = llm.invoke(prompt)
        return response.content
    except Exception as error:
        raise HTTPException(
            status_code=503,
            detail=f"AI model error: {str(error)}"
        )


# Health check
@app.get("/")
def home():
    return {"message": "AI Job Finder API is running"}


# Upload CV
@app.post("/api/upload-cv")
async def upload_cv(file: UploadFile = File(...)):
    global cv_text, cv_path

    if not file.filename.lower().endswith(".pdf"):
        raise HTTPException(
            status_code=400,
            detail="Please upload a PDF file."
        )

    filename = os.path.basename(file.filename)
    cv_path = os.path.join(UPLOAD_DIR, filename)

    content = await file.read()

    with open(cv_path, "wb") as output_file:
        output_file.write(content)

    try:
        reader = PdfReader(cv_path)
        cv_text = "\n".join(
            page.extract_text() or ""
            for page in reader.pages
        )
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Unable to read the PDF."
        )

    if not cv_text.strip():
        raise HTTPException(
            status_code=400,
            detail="No readable text found in the PDF."
        )

    return {
        "message": "CV uploaded successfully",
        "filename": filename
    }


# Search jobs
@app.post("/api/search-jobs")
def search_jobs(request: JobSearchRequest):

    query = (
        f"{request.job_title} jobs "
        f"{request.skills} "
        f"{request.location} vacancies"
    )

    try:
        results = DDGS().text(query, max_results=10)
    except Exception as error:
        raise HTTPException(
            status_code=502,
            detail=f"Job search failed: {str(error)}"
        )

    connection = get_connection()
    cursor = connection.cursor()

    jobs = []

    for result in results:
        title = result.get("title", "Job Opportunity")
        description = result.get("body", "")
        url = result.get("href", "")

        if not url:
            continue

        cursor.execute("""
            INSERT INTO jobs
            (title, company, location, description, url)
            VALUES (?, ?, ?, ?, ?)
        """, (
            title,
            "Not identified",
            request.location,
            description,
            url
        ))

        jobs.append({
            "id": cursor.lastrowid,
            "title": title,
            "company": "Not identified",
            "location": request.location,
            "description": description,
            "url": url
        })

    connection.commit()
    connection.close()

    return {
        "count": len(jobs),
        "jobs": jobs,
        "notice": "Verify each vacancy on its original website."
    }


# Analyse CV against a job
@app.post("/api/match-job/{job_id}")
def match_job(job_id: int):

    if not cv_text:
        raise HTTPException(
            status_code=400,
            detail="Upload your CV first."
        )

    connection = get_connection()

    job = connection.execute(
        "SELECT * FROM jobs WHERE id = ?",
        (job_id,)
    ).fetchone()

    connection.close()

    if not job:
        raise HTTPException(status_code=404, detail="Job not found.")

    prompt = f"""
Compare this candidate CV with the job description.

Do not invent qualifications or experience.

CANDIDATE CV:
{cv_text[:8000]}

JOB TITLE:
{job['title']}

JOB DESCRIPTION:
{job['description']}

Provide:
1. Estimated match score from 0 to 100.
2. Matching skills.
3. Missing or unclear requirements.
4. A short suitability assessment.
"""

    analysis = generate_ai_response(prompt)

    return {
        "job_id": job_id,
        "analysis": analysis
    }


# Generate application email
@app.post("/api/create-draft")
def create_draft(request: DraftRequest):

    if not cv_text:
        raise HTTPException(
            status_code=400,
            detail="Upload your CV first."
        )

    connection = get_connection()

    job = connection.execute(
        "SELECT * FROM jobs WHERE id = ?",
        (request.job_id,)
    ).fetchone()

    if not job:
        connection.close()
        raise HTTPException(status_code=404, detail="Job not found.")

    prompt = f"""
Write a concise and professional job application email.

Use only facts supported by the CV.
Do not invent experience, skills or achievements.

CANDIDATE CV:
{cv_text[:8000]}

JOB TITLE:
{job['title']}

JOB DESCRIPTION:
{job['description']}

Return only the email body.
"""

    body = generate_ai_response(prompt)
    subject = f"Application for {job['title']}"

    cursor = connection.cursor()

    cursor.execute("""
        INSERT INTO applications
        (job_id, recruiter_email, subject, email_body, status)
        VALUES (?, ?, ?, ?, 'Draft')
    """, (
        request.job_id,
        request.recruiter_email,
        subject,
        body
    ))

    application_id = cursor.lastrowid

    connection.commit()
    connection.close()

    return {
        "application_id": application_id,
        "subject": subject,
        "email_body": body,
        "status": "Draft"
    }


# Edit application draft
@app.put("/api/edit-draft/{application_id}")
def edit_draft(application_id: int, request: EditDraftRequest):

    connection = get_connection()

    application = connection.execute(
        "SELECT * FROM applications WHERE id = ?",
        (application_id,)
    ).fetchone()

    if not application or application["status"] != "Draft":
        connection.close()
        raise HTTPException(
            status_code=400,
            detail="Draft not found or cannot be edited."
        )

    connection.execute("""
        UPDATE applications
        SET recruiter_email = ?, subject = ?, email_body = ?
        WHERE id = ?
    """, (
        request.recruiter_email,
        request.subject,
        request.email_body,
        application_id
    ))

    connection.commit()
    connection.close()

    return {"message": "Draft updated successfully."}


# Approve draft
@app.post("/api/approve/{application_id}")
def approve_application(application_id: int):

    connection = get_connection()

    application = connection.execute(
        "SELECT * FROM applications WHERE id = ?",
        (application_id,)
    ).fetchone()

    if not application or application["status"] != "Draft":
        connection.close()
        raise HTTPException(
            status_code=400,
            detail="Only draft applications can be approved."
        )

    if not application["recruiter_email"]:
        connection.close()
        raise HTTPException(
            status_code=400,
            detail="Recruiter email is required."
        )

    connection.execute(
        "UPDATE applications SET status = 'Approved' WHERE id = ?",
        (application_id,)
    )

    connection.commit()
    connection.close()

    return {"message": "Application approved. Not yet sent."}


# Reject draft
@app.post("/api/reject/{application_id}")
def reject_application(application_id: int):

    connection = get_connection()

    application = connection.execute(
        "SELECT * FROM applications WHERE id = ?",
        (application_id,)
    ).fetchone()

    if not application or application["status"] != "Draft":
        connection.close()
        raise HTTPException(
            status_code=400,
            detail="Only draft applications can be rejected."
        )

    connection.execute(
        "UPDATE applications SET status = 'Rejected' WHERE id = ?",
        (application_id,)
    )

    connection.commit()
    connection.close()

    return {"message": "Application rejected."}


# Send approved application
@app.post("/api/send/{application_id}")
def send_application(application_id: int):

    global cv_path

    connection = get_connection()

    application = connection.execute(
        "SELECT * FROM applications WHERE id = ?",
        (application_id,)
    ).fetchone()

    if not application:
        connection.close()
        raise HTTPException(status_code=404, detail="Application not found.")

    if application["status"] != "Approved":
        connection.close()
        raise HTTPException(
            status_code=403,
            detail="Only approved applications can be sent."
        )

    if not cv_path or not os.path.exists(cv_path):
        connection.close()
        raise HTTPException(
            status_code=400,
            detail="Upload your CV again before sending."
        )

    sender = os.getenv("GMAIL_ADDRESS")
    password = os.getenv("GMAIL_APP_PASSWORD")

    if not sender or not password:
        connection.close()
        raise HTTPException(
            status_code=400,
            detail="Gmail credentials are not configured."
        )

    email = EmailMessage()
    email["From"] = sender
    email["To"] = application["recruiter_email"]
    email["Subject"] = application["subject"]
    email.set_content(application["email_body"])

    with open(cv_path, "rb") as cv_file:
        email.add_attachment(
            cv_file.read(),
            maintype="application",
            subtype="pdf",
            filename=os.path.basename(cv_path)
        )

    try:
        with smtplib.SMTP_SSL("smtp.gmail.com", 465) as smtp:
            smtp.login(sender, password)
            smtp.send_message(email)
    except Exception as error:
        connection.close()
        raise HTTPException(
            status_code=502,
            detail=f"Email sending failed: {str(error)}"
        )

    connection.execute(
        "UPDATE applications SET status = 'Sent' WHERE id = ?",
        (application_id,)
    )

    connection.commit()
    connection.close()

    return {"message": "Application email sent successfully."}


# Application history
@app.get("/api/history")
def application_history():

    connection = get_connection()

    applications = connection.execute("""
        SELECT applications.*, jobs.title
        FROM applications
        JOIN jobs ON applications.job_id = jobs.id
        ORDER BY applications.id DESC
    """).fetchall()

    connection.close()

    return [dict(row) for row in applications]
