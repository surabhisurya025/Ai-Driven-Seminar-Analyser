# Classroom Audio Analyzer

This project is an AI engine that analyzes a teacher’s classroom audio transcript.

## Inputs
- Syllabus topics for a chapter
- Transcript text of the teacher’s lecture

## Responsibilities

A. Topic Coverage Analysis
- Identify which syllabus topics were covered
- Identify which topics were partially covered
- Identify which topics were not covered
- Compute a coverage percentage
- Provide exact transcript lines where each topic was mentioned

B. Depth & Quality Scoring
For every topic covered, the engine should output:
- Depth score (0–100)
- Clarity score (0–100)
- Example usage score (0–100)
- Reasoning for each score

C. Teacher Performance Report
The engine should generate:
- Overall teaching score (0–100)
- What the teacher explained well
- What the teacher skipped
- Concrete improvement suggestions

D. Student Notes
Based on the transcript, the engine should generate:
- 5–7 bullet points summary
- Key exam points
- Important formulas/definitions mentioned
- A “Missing but required for exams” section if anything important is missing

E. JSON Output (VERY IMPORTANT)

At the end, the engine should output JSON with the following structure:

```json
{
  "covered_topics": [],
  "partially_covered": [],
  "not_covered": [],
  "coverage_percentage": 0,

  "topic_analysis": {
      "topic_name": {
          "depth": 0,
          "clarity": 0,
          "examples": 0,
          "evidence": ""
      }
  },

  "teacher_report": {
      "overall_score": 0,
      "strengths": [],
      "weaknesses": [],
      "suggestions": []
  },

  "student_notes": {
      "summary": [],
      "exam_points": [],
      "definitions": [],
      "missing_important_points": []
  }
}
```