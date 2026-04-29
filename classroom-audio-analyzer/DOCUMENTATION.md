# DOCUMENTATION.md

This file provides guidance to WARP (warp.dev) when working with code in this repository.

## Project overview

This repository defines an AI engine that analyzes a teacher’s classroom audio transcript against a syllabus for a chapter. The engine consumes:
- A list of syllabus topics for a chapter
- A transcript of the teacher’s lecture

The engine is responsible for four main outputs:
- Topic coverage analysis
- Depth & quality scoring per topic
- Teacher performance report
- Student-facing notes

All results must be emitted in a specific JSON structure (see "JSON output contract").

## Current implementation state

As of now, this repository only contains a conceptual specification in `README.md` and no executable code or tooling configuration (no `pyproject.toml`, `package.json`, test framework config, etc.).

When working in this repo:
- Do not assume a specific language or framework until there is an explicit choice in the codebase (e.g., a `pyproject.toml`, `requirements.txt`, `package.json`, or similar).
- Before adding new tools or frameworks, check with the user which stack they prefer.

Update this file once concrete implementation files and tooling exist.

## High-level architecture (from spec)

The intended engine can be organized around the responsibilities described in `README.md`:

### 1. Topic Coverage Analysis

Inputs:
- Syllabus topics list
- Transcript text

Responsibilities:
- Determine for each topic whether it is fully covered, partially covered, or not covered.
- Compute an overall coverage percentage.
- Capture exact transcript evidence (line(s) or span(s)) where each covered topic is mentioned.

Conceptually, this suggests a module that:
- Normalizes topics and transcript text (tokenization, sentence segmentation, basic cleaning).
- Performs topic matching (semantic similarity or keyword + context) between syllabus topics and transcript segments.
- Aggregates matches to derive coverage labels and percentages.

### 2. Depth & Quality Scoring

For every covered topic, the engine outputs:
- Depth score (0–100)
- Clarity score (0–100)
- Example usage score (0–100)
- Reasoning text for each score

This naturally maps to a per-topic analysis component that:
- Ingests transcript segments associated with a given topic from the coverage phase.
- Evaluates them along the three dimensions (depth, clarity, examples), likely via an LLM or scoring heuristics.
- Produces both numeric scores and explanatory rationales.

### 3. Teacher Performance Report

Global, teacher-level report that includes:
- Overall teaching score (0–100)
- What the teacher explained well
- What the teacher skipped
- Concrete improvement suggestions

This can be modeled as an aggregation layer that:
- Consumes topic-level coverage and quality scores.
- Computes an overall score.
- Summarizes strengths, weaknesses, and improvement suggestions in natural language.

### 4. Student Notes

Student-facing notes derived from the transcript:
- 5–7 bullet-point summary
- Key exam points
- Important formulas/definitions mentioned
- A "Missing but required for exams" section if important syllabus content is not covered

This implies a summarization and gap-detection module that:
- Generates concise bullet summaries oriented toward exam preparation.
- Extracts or synthesizes formulas, definitions, and key points from the transcript.
- Leverages the coverage analysis to identify missing-but-important topics.

### 5. Orchestration Layer

To keep responsibilities clean, design an orchestration layer that:
- Accepts the syllabus topics and transcript as inputs.
- Invokes, in order:
  1. Topic coverage analysis
  2. Topic-level depth & quality scoring
  3. Teacher performance aggregation
  4. Student note generation and gap detection
- Assembles all intermediate outputs into the final JSON contract.

## JSON output contract (critical)

The core output of the engine must conform to the JSON shape specified in `README.md`. At a high level, the structure is:

- `covered_topics`: list of fully covered syllabus topics
- `partially_covered`: list of partially covered topics
- `not_covered`: list of topics not addressed
- `coverage_percentage`: numeric percentage of coverage

- `topic_analysis`: an object keyed by topic name, where each value includes:
  - `depth` (0–100)
  - `clarity` (0–100)
  - `examples` (0–100)
  - `evidence` (string summarizing or quoting the transcript lines that justify the scores)

- `teacher_report`:
  - `overall_score` (0–100)
  - `strengths`: list of what was explained well
  - `weaknesses`: list of what was skipped or weakly covered
  - `suggestions`: list of concrete actionable suggestions

- `student_notes`:
  - `summary`: 5–7 bullet points
  - `exam_points`: key exam-relevant points
  - `definitions`: important formulas/definitions mentioned
  - `missing_important_points`: important but missing content, based on the syllabus

When implementing or modifying the engine:
- Treat this JSON shape as a strict contract for downstream consumers.
- Prefer constructing the final JSON via a dedicated serialization/assembly step that consumes strongly-typed internal data structures.

## Commands and tooling

Currently, this repository does not define any build, lint, or test commands (no language- or framework-specific config files are present).

Before running or adding commands:
- Inspect new configuration files (e.g., `pyproject.toml`, `requirements.txt`, `package.json`) once they exist and update this section with the canonical commands for:
  - Running the engine end-to-end on sample inputs
  - Running the test suite
  - Running a single test case
  - Linting and formatting

Until such tooling exists, any commands you use (e.g., `python script.py`, `pytest`, `npm test`) are ad hoc and should be documented here once they become part of the standard workflow.
