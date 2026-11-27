
# AI Job Finder and Automated Application Assistant

## Project Overview

AI Job Finder is an AI-powered application designed to help candidates discover job opportunities, analyse their CV against job requirements, and prepare personalised job application emails.

The application includes a human approval process to ensure that emails are reviewed before they are sent to recruiters.

## Features

- Job search based on job title, skills and location.
- PDF CV upload and text extraction.
- AI-based CV and job description matching.
- Personalised job application email generation.
- Edit, approve or reject generated email drafts.
- Send approved emails with CV attachments.
- Application history management.

## Technology Stack

### Frontend
- React
- Vite
- CSS

### Backend
- Python
- FastAPI
- REST API

### AI and Search
- LangChain
- Ollama
- TinyLlama
- DuckDuckGo Search

### Database and Document Processing
- SQLite
- PyPDF

### Email
- Gmail SMTP

## Project Structure

- backend: API, AI integration, database and email functionality.
- frontend: React user interface.
- screenshots: Application screenshots.

## Running the Project

### Backend

Install the Python dependencies:

```bash
cd backend
python -m venv venv
source venv/bin/activate
pip install -r requirements.txt
```

Start Ollama and download the model:

```bash
ollama pull tinyllama:latest
```

Start the FastAPI server:

```bash
uvicorn main:app --reload
```

Backend address:

http://127.0.0.1:8000

API documentation:

http://127.0.0.1:8000/docs

### Frontend

Open another terminal:

```bash
cd frontend
npm install
npm run dev
```

Frontend address:

http://localhost:5173

## Human Approval

Generated application emails are saved as drafts. Users can edit, approve or reject drafts. The backend permits sending only after an application has been approved.

## Note

This project is an academic prototype. Job search results should be verified against the original vacancy source. AI-generated assessments are indicative and should be reviewed by the user.
