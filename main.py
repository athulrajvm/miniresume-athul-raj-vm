from fastapi import FastAPI, HTTPException, UploadFile, File, Form, Query
from fastapi.responses import JSONResponse, FileResponse
from pydantic import BaseModel, validator, Field
from typing import Optional, List
import uuid
from datetime import datetime
import os
import shutil
import re
from enum import Enum


app = FastAPI(title="Resume Collector API")

resumes = {}

UPLOAD_DIR = "uploaded_resumes"
if not os.path.exists(UPLOAD_DIR):
    os.makedirs(UPLOAD_DIR)


ALLOWED_EXTENSIONS = {'.pdf', '.doc', '.docx'}

class EducationLevel(str, Enum):
    HIGH_SCHOOL = "High School"
    BACHELORS = "Bachelor's Degree"
    MASTERS = "Master's Degree"
    PHD = "PhD"
    DIPLOMA = "Diploma"
    OTHER = "Other"

# Pydantic model for request validation in this

class ResumeCreate(BaseModel):
    full_name: str
    dob: str
    contact_number: str
    contact_address: str
    education_qualification: EducationLevel
    graduation_year: int
    years_of_experience: float
    skill_set: str

    @validator('full_name')
    def validate_name(cls, v):
        if len(v.strip()) < 2:
            raise ValueError('Name must be at least 2 characters')
        if not re.match(r'^[a-zA-Z\s\.]+$', v):
            raise ValueError('Name should only contain letters, spaces and dots')
        return v.strip()

    @validator('dob')
    def validate_dob(cls, v):
        try:
            dob_date = datetime.strptime(v, '%Y-%m-%d')
            age = (datetime.now() - dob_date).days / 365
            if age < 18:
                raise ValueError('Candidate must be at least 18 years old')
            if age > 100:
                raise ValueError('Please verify the date of birth')
            return v
        except ValueError:
            raise ValueError('Date must be in YYYY-MM-DD format')

    @validator('contact_number')
    def validate_phone(cls, v):
        cleaned = re.sub(r'\D', '', v)
        if len(cleaned) != 10:
            raise ValueError('Phone number must have exactly 10 digits')
        return cleaned

    @validator('graduation_year')
    def validate_grad_year(cls, v):
        current_year = datetime.now().year
        if v < 1970 or v > current_year:
            raise ValueError(f'Graduation year must be between 1970 and {current_year}')
        return v

    @validator('years_of_experience')
    def validate_experience(cls, v):
        if v < 0:
            raise ValueError('Experience cannot be negative')
        if v > 50:
            raise ValueError('Please verify years of experience')
        return v

    @validator('skill_set')
    def validate_skills(cls, v):
        skills = [s.strip() for s in v.split(',') if s.strip()]
        if len(skills) == 0:
            raise ValueError('At least one skill is required')
        if len(skills) > 20:
            raise ValueError('Maximum 20 skills allowed')
        return v

# model for respoense

class ResumeResponse(BaseModel):
    id: str
    full_name: str
    dob: str
    contact_number: str
    contact_address: str
    education_qualification: EducationLevel
    graduation_year: int
    years_of_experience: float
    skill_set: str
    resume_url: str
    created_at: str
    skills_list: List[str]

@app.get("/health", status_code=200)
async def health_check():
    """Simple health check to verify API is running"""
    return {
        "status": "operational",
        "timestamp": datetime.now().isoformat(),
        "version": "1.0.0"
    }



def save_resume_file(file: UploadFile, candidate_id: str) -> str:
    """Helper function to save uploaded file"""

    file_ext = os.path.splitext(file.filename)[1].lower()
    if file_ext not in ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=400,
            detail=f"File type not allowed. Allowed: PDF, DOC, DOCX"
        )
    
    safe_filename = f"{candidate_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}{file_ext}"
    file_path = os.path.join(UPLOAD_DIR, safe_filename)
    
    try:
        with open(file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Error saving file: {str(e)}")
    finally:
        file.file.close()
    
    return file_path

# main endpoint

@app.post("/resumes/", response_model=ResumeResponse, status_code=201)
async def create_resume(
    full_name: str = Form(...),
    dob: str = Form(...),
    contact_number: str = Form(...),
    contact_address: str = Form(...),
    education_qualification: EducationLevel = Form(...),
    graduation_year: int = Form(...),
    years_of_experience: float = Form(...),
    skill_set: str = Form(...),
    resume_file: UploadFile = File(...)
):
    
    try:
        resume_data = ResumeCreate(
            full_name=full_name,
            dob=dob,
            contact_number=contact_number,
            contact_address=contact_address,
            education_qualification=education_qualification,
            graduation_year=graduation_year,
            years_of_experience=years_of_experience,
            skill_set=skill_set
        )
    except Exception as e:
        raise HTTPException(status_code=400, detail=str(e))
    
    candidate_id = str(uuid.uuid4())
    
    try:
        file_path = save_resume_file(resume_file, candidate_id)
        file_url = f"/files/{os.path.basename(file_path)}"
    except Exception as e:
        raise HTTPException(status_code=500, detail="Failed to save resume file")
    
    skills_list = [s.strip() for s in skill_set.split(',') if s.strip()]

    resumes[candidate_id] = {
        "id": candidate_id,
        "full_name": resume_data.full_name,
        "dob": resume_data.dob,
        "contact_number": resume_data.contact_number,
        "contact_address": resume_data.contact_address,
        "education_qualification": resume_data.education_qualification,
        "graduation_year": resume_data.graduation_year,
        "years_of_experience": resume_data.years_of_experience,
        "skill_set": resume_data.skill_set,
        "resume_url": file_url,
        "created_at": datetime.now().isoformat(),
        "skills_list": skills_list
    }
    return resumes[candidate_id]


@app.get("/resumes/", response_model=List[ResumeResponse])
async def list_resumes(
    skill: Optional[str] = Query(None, description="Filter by skill (comma separated)"),
    experience: Optional[float] = Query(None, description="Filter by years of experience"),
    graduation_year: Optional[int] = Query(None, description="Filter by graduation year")
):
    
    result = list(resumes.values())

    if skill:
        skill_filters = [s.strip().lower() for s in skill.split(',')]
        result = [
            r for r in result 
            if any(sf in [sk.lower() for sk in r['skills_list']] for sf in skill_filters)
        ]
    
    if experience is not None:
        result = [
            r for r in result 
            if abs(r['years_of_experience'] - experience) < 0.01
        ]
    
    if graduation_year is not None:
        result = [
            r for r in result 
            if r['graduation_year'] == graduation_year
        ]
    return result

@app.get("/resumes/{candidate_id}", response_model=ResumeResponse)
async def get_candidate(candidate_id: str):
    if candidate_id not in resumes:
        raise HTTPException(
            status_code=404,
            detail=f"Candidate with ID {candidate_id} not found"
        )
    return resumes[candidate_id]


@app.delete("/resumes/{candidate_id}", status_code=204)
async def delete_candidate(candidate_id: str):
    if candidate_id not in resumes:
        raise HTTPException(
            status_code=404,
            detail=f"Candidate with ID {candidate_id} not found"
        )
    
    try:
        file_url = resumes[candidate_id].get('resume_url', '')
        if file_url:
            filename = os.path.basename(file_url)
            file_path = os.path.join(UPLOAD_DIR, filename)
            if os.path.exists(file_path):
                os.remove(file_path)
    except Exception:
        print(f"Warning: Could not delete file for candidate {candidate_id}")
    
    del resumes[candidate_id] 
    return JSONResponse(status_code=204, content={})

@app.get("/files/{filename}")
async def get_uploaded_file(filename: str):
    file_path = os.path.join(UPLOAD_DIR, filename)
    
    if not os.path.exists(file_path):
        raise HTTPException(status_code=404, detail="File not found")
    
    return FileResponse(file_path)