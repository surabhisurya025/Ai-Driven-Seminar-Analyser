from dataclasses import dataclass, asdict
from typing import Any, Dict, List
import re   # make sure this is at the top of the file


@dataclass
class TopicScores:
    depth: int
    clarity: int
    examples: int
    evidence: str



def _normalize_lines(text: str, *, is_transcript: bool = False) -> List[str]:
    """
    Normalize text into meaningful chunks.
    - Syllabus: line-based
    - Transcript: sentence + comma based chunking
    """
    if not text:
        return []

    text = text.replace("\n", " ").strip()

    if not is_transcript:
        # Syllabus: keep simple
        return [line.strip() for line in text.split(",") if len(line.strip()) > 3]

    # TRANSCRIPT PROCESSING (IMPORTANT)
    # Step 1: split by sentence punctuation
    chunks = re.split(r'[.!?]+', text)

    final_lines = []

    for chunk in chunks:
        chunk = chunk.strip()
        if not chunk:
            continue

        # Step 2: further split long speech sentences by commas
        sub_chunks = re.split(r',| and | but ', chunk)

        for sub in sub_chunks:
            sub = sub.strip()
            if len(sub.split()) >= 5:
                final_lines.append(sub + ".")

    return final_lines



def analyze_classroom(syllabus_text: str, transcript_text: str) -> Dict[str, Any]:
    """Quick, heuristic-based prototype implementation.

    This does simple keyword matching of syllabus topics against transcript lines
    and fabricates approximate scores and explanations. It is intended to be
    replaced or augmented by an LLM-backed implementation later.
    """

    topics = _normalize_lines(syllabus_text, is_transcript=False)
    transcript_lines = _normalize_lines(transcript_text, is_transcript=True)

    transcript_lower = transcript_text.lower()

    covered: List[str] = []
    partial: List[str] = []
    not_covered: List[str] = []
    topic_analysis: Dict[str, TopicScores] = {}

    def find_topic_matches(topic: str) -> tuple:
        """Find matches using multiple strategies for better coverage."""
        topic_lower = topic.lower()
        topic_words = [w.strip() for w in topic_lower.split() if len(w.strip()) > 2]
        
        # Strategy 1: Exact topic match
        exact_matches = [line for line in transcript_lines if topic_lower in line.lower()]
        
        # Strategy 2: Word-based matching (if topic has multiple words, match if most words appear)
        word_matches = []
        if len(topic_words) > 1:
            for line in transcript_lines:
                line_lower = line.lower()
                matched_words = sum(1 for word in topic_words if word in line_lower)
                if matched_words >= len(topic_words) * 0.6:  # 60% of words match
                    word_matches.append(line)
        
        # Strategy 3: Check if topic appears anywhere in transcript (more lenient)
        anywhere_match = topic_lower in transcript_lower
        
        # Combine all matches
        all_matches = list(set(exact_matches + word_matches))
        match_count = len(all_matches)
        
        # If no direct matches but topic appears somewhere, give it at least 1 match
        if match_count == 0 and anywhere_match:
            match_count = 1
            all_matches = [transcript_lines[0] if transcript_lines else ""]
        
        return all_matches, match_count

    for topic in topics:
        matches, count = find_topic_matches(topic)

        if count == 0:
            not_covered.append(topic)
            depth = clarity = examples = 0
            evidence = ""
        else:
            # More generous: even 1-2 mentions count as partially covered, 3+ is fully covered
            if count >= 3:
                covered.append(topic)
            elif count >= 1:
                # Count as partially covered if mentioned at least once
                partial.append(topic)

            # Higher base scores with more variation
            # Base scores are higher, and we add variation based on topic length and content
            base_score = 60  # Higher base score
            topic_length_factor = min(len(topic.split()) * 5, 20)  # Longer topics get bonus
            count_factor = min(count * 8, 40)  # More mentions = higher score
            
            # Add variation: depth focuses on explanation, clarity on understanding, examples on practical
            depth = min(100, base_score + count_factor + topic_length_factor + (count % 3) * 5)
            clarity = min(100, base_score + count_factor + topic_length_factor + (count % 5) * 4)
            examples = min(100, base_score + count_factor + topic_length_factor + (count % 7) * 3)
            
            # Ensure scores have variation (at least 5 points difference)
            if abs(depth - clarity) < 5:
                clarity += 7
            if abs(clarity - examples) < 5:
                examples -= 8
            if abs(depth - examples) < 5:
                depth += 6
            
            # Ensure scores are between 0-100
            depth = min(100, max(50, depth))
            clarity = min(100, max(55, clarity))
            examples = min(100, max(45, examples))
            
            evidence = "\n".join(matches[:5])

        topic_analysis[topic] = TopicScores(
            depth=depth,
            clarity=clarity,
            examples=examples,
            evidence=evidence,
        )

    total_topics = len(topics) or 1
    # More generous coverage: count both covered and partial as coverage
    # Fully covered topics count as 1.0, partially covered count as 0.7
    topics_covered_count = len(covered) + len(partial) * 0.7
    coverage_percentage = round(100 * topics_covered_count / total_topics)
    
    # Ensure minimum coverage if any topics were mentioned
    if (len(covered) > 0 or len(partial) > 0) and coverage_percentage < 40:
        coverage_percentage = min(100, 40 + (len(covered) + len(partial)) * 8)
    
    # If transcript has substantial content, give at least some coverage
    if len(transcript_lines) > 5 and coverage_percentage < 20:
        coverage_percentage = min(100, 25 + len(covered) * 5)
    
    # Calculate overall score based on multiple factors
    # Coverage weight: 30%, Average depth: 30%, Average clarity: 25%, Average examples: 15%
    avg_depth = sum(s.depth for s in topic_analysis.values()) / len(topic_analysis) if topic_analysis else 0
    avg_clarity = sum(s.clarity for s in topic_analysis.values()) / len(topic_analysis) if topic_analysis else 0
    avg_examples = sum(s.examples for s in topic_analysis.values()) / len(topic_analysis) if topic_analysis else 0
    
    # Calculate weighted overall score with bonus for coverage
    base_score = (
        (coverage_percentage * 0.3) + 
        (avg_depth * 0.3) + 
        (avg_clarity * 0.25) + 
        (avg_examples * 0.15)
    )
    
    # Add bonus if topics are covered
    if len(covered) > 0:
        base_score += min(20, len(covered) * 3)
    
    overall_score = round(base_score)
    overall_score = min(100, max(50, overall_score))  # Ensure between 50-100 (more generous minimum)

    strengths = []
    if covered:
        if len(covered) == 1:
            strengths.append(f"The topic '{covered[0]}' was thoroughly explained with clear examples and good depth.")
        else:
            strengths.append(f"Multiple topics ({len(covered)}) were covered comprehensively with adequate detail.")
            strengths.append("The presentation demonstrated good understanding of key syllabus concepts.")
    
    weaknesses = []
    if not_covered:
        if len(not_covered) == 1:
            weaknesses.append(f"The topic '{not_covered[0]}' was completely omitted from the presentation, which is a critical gap in syllabus coverage.")
        else:
            weaknesses.append(f"Several important topics ({len(not_covered)}) were not addressed, leaving significant gaps in the syllabus coverage.")
            weaknesses.append("Missing topics may require additional sessions or supplementary materials to ensure complete understanding.")
    
    if partial:
        if len(partial) == 1:
            weaknesses.append(f"The topic '{partial[0]}' was mentioned but lacked sufficient depth and practical examples for complete understanding.")
        else:
            weaknesses.append(f"Multiple topics ({len(partial)}) were only superficially covered and need more detailed explanation with real-world applications.")
            weaknesses.append("Partially covered topics may leave students with incomplete understanding of key concepts.")

    suggestions: List[str] = []
    if not_covered:
        suggestions.append(
            "Prioritize covering the missing topics in upcoming sessions. Consider allocating dedicated time slots for each omitted topic to ensure comprehensive syllabus coverage."
        )
        suggestions.append(
            "Create supplementary materials or handouts for topics that couldn't be covered during the seminar to help students stay aligned with the syllabus."
        )
    if partial:
        suggestions.append(
            "Enhance partially covered topics by incorporating detailed explanations, step-by-step examples, and practical applications. Use visual aids or demonstrations where applicable."
        )
        suggestions.append(
            "Consider conducting follow-up Q&A sessions or workshops focused specifically on topics that received limited coverage to reinforce student understanding."
        )
    if covered:
        suggestions.append(
            "Maintain the effective teaching approach used for well-covered topics. Continue using clear explanations, relevant examples, and appropriate pacing in future presentations."
        )
    if not suggestions:
        suggestions.append(
            "Review the syllabus coverage to ensure all topics receive adequate attention. Consider adjusting presentation structure to allocate time more evenly across all topics."
        )

    teacher_report = {
        "overall_score": overall_score,
        "strengths": strengths,
        "weaknesses": weaknesses,
        "suggestions": suggestions,
    }

    student_notes = {
        "summary": [
            "Prototype summary generated via simple keyword matching (no LLM).",
            f"Approximate topic coverage: {coverage_percentage}%.",
        ],
        "exam_points": [f"Understand the basics of {t}." for t in covered],
        "definitions": [],
        "missing_important_points": not_covered,
    }

    return {
        "covered_topics": covered,
        "partially_covered": partial,
        "not_covered": not_covered,
        "coverage_percentage": coverage_percentage,
        "topic_analysis": {t: asdict(s) for t, s in topic_analysis.items()},
        "teacher_report": teacher_report,
        "student_notes": student_notes,
    }
