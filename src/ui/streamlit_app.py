import json
import os
import shutil
import time
from typing import List

import pandas as pd
import requests
import streamlit as st

# Check if running in Streamlit context
try:
    from streamlit.runtime.scriptrunner import get_script_run_ctx

    if get_script_run_ctx() is None:
        st.warning("This app should be run with 'streamlit run' command.")
except ImportError:
    pass


def clear_data_directories():
    """Clear the data/resumes and data/job_descriptions directories on app start."""
    try:
        resumes_dir = os.path.join(os.getcwd(), "data", "resumes")
        job_descriptions_dir = os.path.join(os.getcwd(), "data", "job_descriptions")

        # Clear resumes directory
        if os.path.exists(resumes_dir):
            for filename in os.listdir(resumes_dir):
                file_path = os.path.join(resumes_dir, filename)
                try:
                    if os.path.isfile(file_path) or os.path.islink(file_path):
                        os.unlink(file_path)
                    elif os.path.isdir(file_path):
                        shutil.rmtree(file_path)
                except Exception as e:
                    print(f"Failed to delete {file_path}. Reason: {e}")

        # Clear job descriptions directory
        if os.path.exists(job_descriptions_dir):
            for filename in os.listdir(job_descriptions_dir):
                file_path = os.path.join(job_descriptions_dir, filename)
                try:
                    if os.path.isfile(file_path) or os.path.islink(file_path):
                        os.unlink(file_path)
                    elif os.path.isdir(file_path):
                        shutil.rmtree(file_path)
                except Exception as e:
                    print(f"Failed to delete {file_path}. Reason: {e}")

        # Ensure directories exist
        os.makedirs(resumes_dir, exist_ok=True)
        os.makedirs(job_descriptions_dir, exist_ok=True)

    except Exception as e:
        print(f"Error clearing data directories: {e}")


# Clear data directories on app start
if "data_cleared" not in st.session_state:
    clear_data_directories()
    st.session_state.data_cleared = True

# Configure page
st.set_page_config(page_title="Resume Analyzer Agent", page_icon="📋", layout="wide")

st.title("📋 Resume Analyzer Agent")
st.markdown("Upload resumes and job description to find the best matches!")

# Sidebar for configuration
st.sidebar.header("Configuration")

# Show data cleared status
if st.session_state.get("data_cleared", False):
    st.sidebar.success("📁 Data directories cleared on startup")

# Manual clear button
if st.sidebar.button("🗑️ Clear Data Directories"):
    clear_data_directories()
    st.sidebar.success("📁 Data directories cleared manually")
    st.rerun()

api_key = st.sidebar.text_input(
    "OpenAI API Key", type="password", help="Enter your OpenAI API key"
)

if api_key:
    # Set environment variable
    os.environ["OPENAI_API_KEY"] = api_key

# Main interface
col1, col2 = st.columns([1, 1])

with col1:
    st.header("Job Description")
    job_description = st.text_area(
        "Enter the job description:",
        height=300,
        placeholder="Paste the job description here...",
    )

with col2:
    st.header("Upload Resumes")
    uploaded_files = st.file_uploader(
        "Choose resume files",
        accept_multiple_files=True,
        type=["pdf", "docx", "txt"],
        help="Upload multiple resume files (PDF, DOCX, or TXT)",
    )

    if uploaded_files:
        st.write(f"📁 {len(uploaded_files)} files uploaded:")
        for file in uploaded_files:
            st.write(f"- {file.name}")

# Analysis button
if st.button(
    "🔍 Analyze Resumes", disabled=not (job_description and uploaded_files and api_key)
):
    if not api_key:
        st.error("Please enter your OpenAI API key in the sidebar.")
    else:
        with st.spinner("Analyzing resumes... This may take a few minutes."):
            try:
                # Import modules inside the try block to avoid context issues
                import shutil

                # Import the matcher only when needed
                from src.matching.resume_matcher import ResumeMatcher

                matcher = ResumeMatcher()

                # Create timestamp for unique file naming
                timestamp = int(time.time())

                # Define directories
                resumes_dir = os.path.join(os.getcwd(), "data", "resumes")
                job_descriptions_dir = os.path.join(
                    os.getcwd(), "data", "job_descriptions"
                )

                # Save uploaded resume files
                saved_resume_paths = []
                for file in uploaded_files:
                    # Add timestamp to filename to avoid conflicts
                    filename = f"{timestamp}_{file.name}"
                    file_path = os.path.join(resumes_dir, filename)
                    with open(file_path, "wb") as f:
                        f.write(file.getbuffer())
                    saved_resume_paths.append(file_path)

                # Save job description
                job_filename = f"job_description_{timestamp}.txt"
                job_file_path = os.path.join(job_descriptions_dir, job_filename)
                with open(job_file_path, "w") as f:
                    f.write(job_description)

                # Run analysis
                results = matcher.run_full_analysis(resumes_dir, job_file_path)

                # Display results
                st.success("✅ Analysis completed!")

                # Summary
                st.header("📊 Analysis Summary")
                summary = results["analysis_summary"]

                col1, col2, col3, col4 = st.columns(4)
                with col1:
                    st.metric("Total Candidates", summary["total_candidates"])
                with col2:
                    st.metric("Average Score", f"{summary['average_score']}%")
                with col3:
                    st.metric("Top Score", f"{summary['top_candidate']['score']}%")
                with col4:
                    st.metric("Above 70%", summary["candidates_above_70"])

                # Candidates ranking
                st.header("🏆 Candidate Rankings")

                candidates = results["ranked_candidates"]

                # Create DataFrame for display
                display_data = []
                for candidate in candidates:
                    # Extract contact info from the match analysis
                    contact_info = candidate.get("contact_info", {})
                    email = "N/A"

                    # Try different ways to get email
                    if isinstance(contact_info, dict):
                        email = contact_info.get("email", "N/A")

                    display_data.append(
                        {
                            "Rank": candidate["rank"],
                            "Candidate": candidate["filename"],
                            "Score": f"{candidate.get('final_score', 0)}%",
                            "Email": email,
                        }
                    )

                df = pd.DataFrame(display_data)
                st.dataframe(df, use_container_width=True)

                # Detailed analysis for top candidates
                st.header("🔍 Detailed Analysis")

                for i, candidate in enumerate(candidates[:10]):  # Show top 3
                    with st.expander(
                        f"#{candidate['rank']} - {candidate['filename']} ({candidate.get('final_score', 0)}%)"
                    ):

                        col1, col2 = st.columns(2)

                        with col1:
                            st.subheader("✅ Strengths")
                            match_analysis = candidate.get("match_analysis", {})
                            if "matching_skills" in match_analysis:
                                for skill in match_analysis["matching_skills"]:
                                    st.write(f"- {skill}")

                            st.subheader("📧 Contact Info")
                            contact_info = candidate.get("contact_info", {})
                            if isinstance(contact_info, dict):
                                if contact_info.get("email"):
                                    st.write(f"Email: {contact_info['email']}")
                                if contact_info.get("phone"):
                                    st.write(f"Phone: {contact_info['phone']}")
                            else:
                                st.write("Contact info not available")

                        with col2:
                            st.subheader("❌ Missing Skills")
                            if "missing_skills" in match_analysis:
                                for skill in match_analysis["missing_skills"]:
                                    st.write(f"- {skill}")

                            st.subheader("💼 Experience")
                            experience_relevance = match_analysis.get(
                                "experience_relevance", ""
                            )
                            if experience_relevance:
                                st.write(experience_relevance)
                            else:
                                st.write("Experience information not available")

                        # Full analysis text
                        if "analysis_text" in match_analysis:
                            st.subheader("📝 Full Analysis")
                            st.text_area(
                                "",
                                match_analysis["analysis_text"],
                                height=150,
                                key=f"analysis_{i}",
                            )

                # Download results
                st.header("💾 Export Results")
                results_json = json.dumps(results, indent=2)
                st.download_button(
                    label="Download Full Results (JSON)",
                    data=results_json,
                    file_name="resume_analysis_results.json",
                    mime="application/json",
                )

            except Exception as e:
                st.error(f"An error occurred during analysis: {str(e)}")

# Instructions
with st.expander("ℹ️ How to use"):
    st.markdown(
        """
    1. **Enter your OpenAI API Key** in the sidebar
    2. **Paste the job description** in the left text area
    3. **Upload resume files** (PDF, DOCX, or TXT format)
    4. **Click 'Analyze Resumes'** to start the analysis
    5. **Review the results** including rankings and detailed analysis
    6. **Download the results** for further use
    
    The system will:
    - Extract information from each resume
    - Match skills and experience against job requirements
    - Rank candidates based on relevance
    - Provide detailed analysis for top candidates
    """
    )

# Prevent direct execution
if __name__ == "__main__":
    print(
        "This is a Streamlit app. Please run with: streamlit run src/ui/streamlit_app.py"
    )
    print("Or use the safe runner: python run_streamlit_safe.py")
