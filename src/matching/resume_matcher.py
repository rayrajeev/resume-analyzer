import glob
import os
from typing import Dict, List

from ..data_processing.job_parser import JobDescriptionParser
from ..data_processing.resume_parser import ResumeParser
from ..genai.llm_processor import LLMProcessor


class ResumeMatcher:
    def __init__(self):
        self.resume_parser = ResumeParser()
        self.job_parser = JobDescriptionParser()
        self.llm_processor = LLMProcessor()

    def process_resumes(self, resume_folder_path: str) -> List[Dict]:
        """Process all resumes in a folder"""
        supported_formats = ["*.pdf", "*.docx", "*.txt"]
        resume_files = []

        for format in supported_formats:
            resume_files.extend(glob.glob(os.path.join(resume_folder_path, format)))

        processed_resumes = []

        for resume_file in resume_files:
            print(f"Processing: {resume_file}")

            # Parse resume
            parsed_data = self.resume_parser.parse_resume(resume_file)

            # Enhanced extraction with LLM
            # structured_data = self.llm_processor.extract_resume_structured_data(
            #     parsed_data["raw_text"]
            # )

            # Combine data
            resume_data = {
                "raw_text": parsed_data["raw_text"],
                "filename": os.path.basename(resume_file),
            }

            processed_resumes.append(resume_data)

        return processed_resumes

    def analyze_candidates(
        self, resumes: List[Dict], job_description: str
    ) -> List[Dict]:
        """Analyze all candidates against job description"""
        candidates_analysis = []

        for resume in resumes:
            print(f"Analyzing candidate: {resume['filename']}")

            # Get job match analysis
            match_analysis = self.llm_processor.analyze_job_match(
                resume["raw_text"], job_description
            )

            # Combine all data
            candidate_result = {
                "filename": resume["filename"],
                "contact_info": match_analysis.get("contact_info", {}),
                "match_analysis": match_analysis,
                **match_analysis,  # Flatten match analysis for easy access
            }

            candidates_analysis.append(candidate_result)

        return candidates_analysis

    def rank_candidates(self, candidates_analysis: List[Dict]) -> List[Dict]:
        """Rank candidates based on their analysis scores and criteria"""
        if not candidates_analysis:
            return []

        # Calculate final score for each candidate
        for candidate in candidates_analysis:
            match_analysis = candidate.get("match_analysis", {})

            # Get the overall match score from analysis
            base_score = match_analysis.get("overall_match_score", 0) or 0
            technology_score = match_analysis.get("technology_match_score", 0) or 0

            # Apply additional scoring criteria with heavier weight on technology matching
            bonus_points = 0
            penalty_points = 0

            # Heavy penalty for critical missing skills (especially technology skills)
            critical_missing = match_analysis.get("critical_missing_skills", []) or []
            if len(critical_missing) >= 3:
                penalty_points += 30  # Major penalty for missing many critical skills
            elif len(critical_missing) >= 2:
                penalty_points += 20
            elif len(critical_missing) >= 1:
                penalty_points += 10

            # Technology match bonus/penalty - this is the key improvement
            if technology_score >= 80:
                bonus_points += 15  # Strong technology match
            elif technology_score >= 60:
                bonus_points += 5   # Decent technology match
            elif technology_score <= 30:
                penalty_points += 25  # Poor technology match - major penalty

            # Bonus for having many matching skills
            matching_skills = match_analysis.get("matching_skills", []) or []
            if len(matching_skills) >= 7:
                bonus_points += 10
            elif len(matching_skills) >= 5:
                bonus_points += 5

            # Standard penalty for many missing skills
            missing_skills = match_analysis.get("missing_skills", []) or []
            if len(missing_skills) >= 7:
                penalty_points += 10
            elif len(missing_skills) >= 5:
                penalty_points += 5

            # Bonus for relevant experience
            experience_relevance = match_analysis.get("experience_relevance", "") or ""
            if (
                "highly relevant" in experience_relevance.lower()
                or "excellent" in experience_relevance.lower()
                or "perfect" in experience_relevance.lower()
            ):
                bonus_points += 10
            elif (
                "relevant" in experience_relevance.lower()
                or "good" in experience_relevance.lower()
                or "suitable" in experience_relevance.lower()
            ):
                bonus_points += 5

            # Calculate final score with emphasis on technology matching
            # Weight the technology score more heavily in the final calculation
            weighted_score = (base_score * 0.6) + (technology_score * 0.4)
            final_score = max(0, min(100, weighted_score + bonus_points - penalty_points))

            # Add calculated fields to candidate
            candidate["final_score"] = round(final_score, 1)
            candidate["technology_match_score"] = technology_score
            candidate["bonus_points"] = bonus_points
            candidate["penalty_points"] = penalty_points
            candidate["ranking_details"] = {
                "base_score": base_score,
                "technology_score": technology_score,
                "weighted_score": round(weighted_score, 1),
                "matching_skills_count": len(matching_skills),
                "missing_skills_count": len(missing_skills),
                "critical_missing_count": len(critical_missing),
                "experience_relevance_rating": self._rate_experience_relevance(
                    experience_relevance
                ),
            }

        # Sort candidates by final score (highest first)
        ranked_candidates = sorted(
            candidates_analysis, key=lambda x: x.get("final_score", 0), reverse=True
        )

        # Add rank position to each candidate
        for i, candidate in enumerate(ranked_candidates):
            candidate["rank"] = i + 1

        return ranked_candidates

    def _rate_experience_relevance(self, experience_text: str) -> str:
        """Rate the experience relevance based on text content"""
        if not experience_text:
            return "not_specified"

        text_lower = experience_text.lower()
        if any(
            word in text_lower for word in ["highly relevant", "excellent", "perfect"]
        ):
            return "excellent"
        elif any(word in text_lower for word in ["relevant", "good", "suitable"]):
            return "good"
        elif any(word in text_lower for word in ["somewhat", "partially", "limited"]):
            return "limited"
        else:
            return "fair"

    def run_full_analysis(self, resume_folder: str, job_description_file: str) -> Dict:
        """Run complete analysis pipeline"""

        # Load job description
        with open(job_description_file, "r", encoding="utf-8") as f:
            job_description = f.read()

        # Process all resumes
        print("Processing resumes...")
        processed_resumes = self.process_resumes(resume_folder)

        # Analyze candidates
        print("Analyzing candidates...")
        candidates_analysis = self.analyze_candidates(
            processed_resumes, job_description
        )

        # Rank candidates
        print("Ranking candidates...")
        ranked_candidates = self.rank_candidates(candidates_analysis)

        return {
            "total_candidates": len(ranked_candidates),
            "ranked_candidates": ranked_candidates,
            "analysis_summary": self.generate_summary(ranked_candidates),
        }

    def generate_summary(self, ranked_candidates: List[Dict]) -> Dict:
        """Generate analysis summary"""
        if not ranked_candidates:
            return {"message": "No candidates analyzed"}

        top_candidate = ranked_candidates[0]
        avg_score = sum(c.get("final_score", 0) for c in ranked_candidates) / len(
            ranked_candidates
        )

        return {
            "top_candidate": {
                "filename": top_candidate["filename"],
                "score": top_candidate.get("final_score", 0),
            },
            "average_score": round(avg_score, 2),
            "total_candidates": len(ranked_candidates),
            "candidates_above_70": len(
                [c for c in ranked_candidates if c.get("final_score", 0) >= 70]
            ),
        }
