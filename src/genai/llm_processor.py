import json
import os
import re
from typing import Dict, List, Optional

from openai import OpenAI
from pydantic import BaseModel, ValidationError


class JobMatchAnalysis(BaseModel):
    overall_match_score: Optional[int] = None
    matching_skills: Optional[List[str]] = None
    missing_skills: Optional[List[str]] = None
    critical_missing_skills: Optional[List[str]] = None
    technology_match_score: Optional[int] = None
    experience_relevance: Optional[str] = None
    strengths: Optional[List[str]] = None
    areas_of_concern: Optional[List[str]] = None
    contact_info: Optional[Dict[str, str]] = None


class LLMProcessor:

    def __init__(self, api_key: Optional[str] = None):
        self.client = OpenAI(api_key=api_key or os.getenv("OPENAI_API_KEY"))

    def extract_key_technologies(self, job_description: str) -> List[str]:
        """Extract key technologies and programming languages from job description"""
        # Common technology patterns
        tech_patterns = [
            r'\b(Java|JavaScript|Python|C\+\+|C#|Ruby|PHP|Go|Rust|Swift|Kotlin)\b',
            r'\b(React|Angular|Vue|Node\.js|Spring|Django|Flask|Express)\b',
            r'\b(AWS|Azure|GCP|Docker|Kubernetes|Jenkins|Git)\b',
            r'\b(SQL|PostgreSQL|MySQL|MongoDB|Redis|Cassandra)\b',
            r'\b(HTML|CSS|REST|GraphQL|Microservices|API)\b'
        ]
        
        technologies = set()
        for pattern in tech_patterns:
            matches = re.findall(pattern, job_description, re.IGNORECASE)
            technologies.update([match.lower() for match in matches])
        
        return list(technologies)

    def analyze_job_match(self, resume_data: str, job_description: str) -> Dict:
        # Extract key technologies from job description
        key_technologies = self.extract_key_technologies(job_description)
        
        prompt = f"""
        You are an expert technical recruiter. Analyze how well this candidate matches the job requirements with special focus on technology alignment.

        Candidate Profile:
        {resume_data}

        Job Description:
        {job_description}

        Key Technologies Required: {', '.join(key_technologies)}

        CRITICAL INSTRUCTIONS:
        1. Pay special attention to technology stack alignment. If the job requires Java and the candidate has Node.js but no Java, this should significantly impact the score.
        2. Distinguish between core/critical skills vs nice-to-have skills.
        3. Weight programming languages and frameworks heavily in scoring.
        4. Consider years of experience with specific technologies.

        Provide analysis in the following JSON format:
        {{
            "overall_match_score": <integer between 0-100>,
            "technology_match_score": <integer between 0-100 based on how well candidate's tech stack matches job requirements>,
            "matching_skills": ["skill1", "skill2", "skill3"],
            "missing_skills": ["skill1", "skill2", "skill3"],
            "critical_missing_skills": ["critical_skill1", "critical_skill2"],
            "experience_relevance": "<detailed description of experience relevance>",
            "strengths": ["strength1", "strength2", "strength3"],
            "areas_of_concern": ["concern1", "concern2", "concern3"],
            "contact_info": {{"email": "<email>", "phone": "<phone>"}}
        }}

        SCORING GUIDELINES:
        - If candidate lacks primary programming language/framework (e.g., Java for Java dev role): max 40 points
        - If candidate has related but different tech (e.g., Node.js for Java role): max 60 points
        - If candidate has exact tech match with good experience: 70-90 points
        - If candidate exceeds requirements: 90-100 points
        
        Technology match score should reflect how well the candidate's technical skills align with the specific technologies mentioned in the job description.

        Important:
        - matching_skills, missing_skills, critical_missing_skills, strengths, and areas_of_concern must be arrays of strings
        - overall_match_score and technology_match_score must be integers between 0-100
        - critical_missing_skills should include must-have technologies/skills that candidate lacks
        - If any information is not available, use null for that field
        - Return only valid JSON, no additional text
        """
        try:
            response = self.client.chat.completions.create(
                model="gpt-3.5-turbo",
                messages=[{"role": "user", "content": prompt}],
                temperature=0.1,
                max_tokens=1500,
            )
            content = response.choices[0].message.content

            # Clean up the response - remove any markdown code blocks
            if content.startswith("```json"):
                content = content[7:]
            if content.endswith("```"):
                content = content[:-3]
            content = content.strip()

            try:
                data = json.loads(content)
                parsed = JobMatchAnalysis(**data)
                return parsed.model_dump()
            except json.JSONDecodeError as je:
                print(f"JSON decode error: {je}")
                return {"json_error": str(je), "raw_content": content}
            except ValidationError as ve:
                print(f"Validation error: {ve}")
                # Try to fix common issues automatically
                try:
                    # Convert string values to lists where expected
                    if isinstance(data.get("areas_of_concern"), str):
                        data["areas_of_concern"] = [data["areas_of_concern"]]
                    if isinstance(data.get("matching_skills"), str):
                        data["matching_skills"] = [data["matching_skills"]]
                    if isinstance(data.get("missing_skills"), str):
                        data["missing_skills"] = [data["missing_skills"]]
                    if isinstance(data.get("critical_missing_skills"), str):
                        data["critical_missing_skills"] = [data["critical_missing_skills"]]
                    if isinstance(data.get("strengths"), str):
                        data["strengths"] = [data["strengths"]]

                    parsed = JobMatchAnalysis(**data)
                    return parsed.model_dump()
                except Exception:
                    return {
                        "validation_error": str(ve),
                        "raw_content": content,
                        "parsed_data": data,
                    }
        except Exception as e:
            print(f"Error analyzing match: {e}")
            return {"error": str(e)}
