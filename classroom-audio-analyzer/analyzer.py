# analyzer.py
import os
import subprocess
import tempfile
import math
import shutil
import re
from typing import List, Dict, Any

import numpy as np
from sentence_transformers import SentenceTransformer, util

# If you have faster-whisper installed:
try:
    from faster_whisper import WhisperModel
    HAVE_WHISPER = True
except Exception:
    HAVE_WHISPER = False

# Load embedding model once
EMBED_MODEL = SentenceTransformer("all-MiniLM-L6-v2")

# Whisper model lazy init
_whisper_model = None
def _get_whisper_model():
    global _whisper_model
    if _whisper_model is None:
        if not HAVE_WHISPER:
            raise RuntimeError("faster-whisper is required for transcription. Install it or provide transcript manually.")
        _whisper_model = WhisperModel("base", device="cpu", compute_type="int8_float32")
    return _whisper_model

def _get_ffmpeg_binary() -> str:
    """Locate the ffmpeg executable in a cross-platform way.

    On Windows, WinError 2 ("system cannot find the file specified") usually means
    that the ffmpeg binary is not installed or not on PATH. We first honor an
    explicit FFMPEG_PATH env var, then fall back to whatever is discoverable
    via shutil.which().
    """
    # Allow the user to override via environment variable
    explicit_path = os.environ.get("FFMPEG_PATH") or os.environ.get("FFMPEG_BIN")
    if explicit_path and os.path.isfile(explicit_path):
        return explicit_path

    # Try to locate ffmpeg on PATH
    ffmpeg_binary = shutil.which("ffmpeg") or shutil.which("ffmpeg.exe")
    if ffmpeg_binary:
        return ffmpeg_binary

    raise RuntimeError(
        "ffmpeg binary not found. Please install ffmpeg and ensure it is available "
        "on your PATH, or set the FFMPEG_PATH environment variable to the full "
        "path of ffmpeg.exe."
    )

def _extract_audio_from_video(video_path: str, out_path: str):
    """Use ffmpeg to extract mono 16kHz wav audio from a video file.

    This wraps subprocess.run with clearer error messages so that UI callers
    don't just see a bare WinError 2.
    """
    ffmpeg_bin = _get_ffmpeg_binary()
    cmd = [
        ffmpeg_bin,
        "-y",
        "-i", video_path,
        "-vn",
        "-ac", "1",
        "-ar", "16000",
        "-f", "wav",
        out_path,
    ]
    try:
        subprocess.run(cmd, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)
    except FileNotFoundError as exc:
        # This should be rare now because _get_ffmpeg_binary() already checks,
        # but keep it for safety.
        raise RuntimeError(
            "Failed to run ffmpeg. Make sure ffmpeg is installed and the "
            "FFMPEG_PATH environment variable (if set) is correct."
        ) from exc
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(
            f"ffmpeg failed while extracting audio from '{video_path}'. "
            "Check that the video file is valid and ffmpeg supports its format."
        ) from exc

def transcribe_video_path(video_path: str) -> str:
    """Extract audio from the given video path and transcribe using faster-whisper.

    Returns the combined transcript string.

    We keep segment boundaries as line breaks so downstream sentence splitting
    can still work even if the recognizer outputs little or no punctuation.
    """
    audio_tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".wav")
    audio_tmp.close()
    try:
        _extract_audio_from_video(video_path, audio_tmp.name)
        model = _get_whisper_model()
        segments, info = model.transcribe(audio_tmp.name, beam_size=5)
        # One segment per "pseudo sentence" line
        lines = [seg.text.strip() for seg in segments if seg.text.strip()]
        text = "\n".join(lines)
        return text
    finally:
        try:
            os.unlink(audio_tmp.name)
        except:
            pass

# -------------------------
# Analysis logic
# -------------------------

def _split_sentences(text: str) -> List[str]:
    """Robust sentence splitter for noisy / unpunctuated ASR transcripts.

    Strategy:
    1. Respect explicit line breaks first (each line is a coarse sentence).
    2. Within each line, further split on punctuation boundaries using regex.
    3. If there is effectively no punctuation at all, fall back to fixed-size
       word chunks (so we never treat the whole transcript as one giant
       sentence).
    """
    if not text:
        return []

    # Normalize Windows / Unix newlines
    raw_lines = [ln.strip() for ln in re.split(r"[\r\n]+", text) if ln.strip()]
    pieces: List[str] = []

    # Regex that splits *after* ., ?, ! when followed by whitespace or end of line
    sentence_splitter = re.compile(r"(?<=[.!?])\s+")

    for line in raw_lines:
        # If the line has punctuation, split on it; else keep as a whole
        if any(p in line for p in ".?!"):
            parts = sentence_splitter.split(line)
        else:
            parts = [line]
        for part in parts:
            part = part.strip()
            if part:
                pieces.append(part)

    # If we still ended up with just one huge chunk and there is almost no
    # punctuation (typical ASR with no punctuation), break it into word chunks.
    joined = " ".join(pieces)
    if len(pieces) <= 1 and not any(ch in joined for ch in ".?!"):
        words = joined.split()
        chunk_size = 15  # ~15 words per pseudo sentence
        chunks = [" ".join(words[i : i + chunk_size]) for i in range(0, len(words), chunk_size)]
        pieces = [c for c in chunks if c]

    return pieces

def cosine_sim(a: np.ndarray, b: np.ndarray) -> float:
    return float(util.cos_sim(a, b).item())

def analyze_classroom(syllabus_text: str,
                      transcript_text: str,
                      presenter: str = "",
                      weights: Dict[str, int] = None,
                      thresholds: Dict[str, float] = None) -> Dict[str, Any]:
    """
    Main function returning the JSON contract described in README.
    weights: dict with keys depth, clarity, examples (values arbitrary, we'll normalize)
    thresholds: dict with keys 'cover' and 'partial' for similarity thresholds
    """
    if weights is None:
        weights = {"depth": 30, "clarity": 35, "examples": 35}
    if thresholds is None:
        thresholds = {"cover": 0.7, "partial": 0.4}

    # Normalize syllabus topics
    topics = [t.strip() for t in syllabus_text.splitlines() if t.strip()]
    sentences = _split_sentences(transcript_text)

    # Embeddings
    if topics:
        topic_embs = EMBED_MODEL.encode(topics, convert_to_tensor=True)
    else:
        topic_embs = None
    if sentences:
        sent_embs = EMBED_MODEL.encode(sentences, convert_to_tensor=True)
    else:
        sent_embs = None

    covered = []
    partial = []
    not_covered = []
    topic_analysis = {}

    # For novelty: average of per-sentence max similarity to any topic
    per_sentence_max_sim = []

    for i, topic in enumerate(topics):
        # compute similarity to each sentence
        if sent_embs is not None and topic_embs is not None:
            sims = util.cos_sim(topic_embs[i], sent_embs).cpu().numpy().flatten()
            max_idx = int(sims.argmax())
            max_sim = float(sims[max_idx])
        else:
            sims = []
            max_sim = 0.0
            max_idx = 0

        # classify
        if max_sim >= thresholds.get("cover", 0.7):
            status = "covered"
            covered.append(topic)
        elif max_sim >= thresholds.get("partial", 0.4):
            status = "partially_covered"
            partial.append(topic)
        else:
            status = "not_covered"
            not_covered.append(topic)

        # evidence sentences (top 2)
        evidence_idxs = np.argsort(-sims)[:2] if len(sims) > 0 else []
        evidence_texts = [sentences[int(idx)].strip() for idx in evidence_idxs] if len(sims) > 0 else []

        # Depth heuristic: proportion of sentences that have sim > partial threshold
        depth_count = int((sims >= thresholds.get("partial", 0.4)).sum()) if len(sims) > 0 else 0
        depth_score = min(100, int((depth_count / max(1, len(sentences))) * 100 * 1.2))  # scaled

        # Clarity heuristic: shorter sentences + few filler words => higher clarity
        filler_words = {"um", "uh", "like", "you know", "so", "actually"}
        sent_sample = " ".join(evidence_texts).lower()
        filler_count = sum(sent_sample.count(w) for w in filler_words)
        avg_sent_len = (sum(len(s.split()) for s in sentences) / max(1, len(sentences)))
        clarity_score = max(20, int(100 - (avg_sent_len - 12) * 4 - filler_count * 6))
        clarity_score = max(0, min(100, clarity_score))

        # Examples heuristic: count phrases typical for examples
        example_phrases = ["for example", "for instance", "e.g.", "such as", "we demonstrate", "we show"]
        examples_count = sum(sent.lower().count(phr) for sent in sentences for phr in example_phrases)
        examples_score = min(100, examples_count * 30)

        topic_analysis[topic] = {
            "depth": depth_score,
            "clarity": clarity_score,
            "examples": examples_score,
            "evidence": evidence_texts,
            "max_similarity": max_sim
        }

        # accumulate for novelty
        if len(sims) > 0:
            # per-sentence max sims: add for sentences matched to topic
            per_sentence_max_sim.append(max_sim)

    # coverage percentage
    total = len(topics) or 1
    coverage_percentage = int((len(covered) + 0.5 * len(partial)) / total * 100)

    # novelty: lower average similarity to topics => higher novelty
    if per_sentence_max_sim:
        avg_sim = float(np.mean(per_sentence_max_sim))
        novelty = max(0.0, min(100.0, (1.0 - avg_sim) * 100.0))
    else:
        novelty = 50.0

    # aggregate teacher_report
    # compute weighted average across topics using provided weights
    # normalize weights
    w_total = max(1, weights.get("depth", 0) + weights.get("clarity", 0) + weights.get("examples", 0))
    w_depth = weights.get("depth", 0) / w_total
    w_clarity = weights.get("clarity", 0) / w_total
    w_examples = weights.get("examples", 0) / w_total

    topic_scores = []
    strengths = []
    weaknesses = []
    suggestions = []

    for topic, vals in topic_analysis.items():
        score = vals["depth"] * w_depth + vals["clarity"] * w_clarity + vals["examples"] * w_examples
        topic_scores.append(score)

        # collect strengths/weaknesses heuristics
        if vals["depth"] > 70 and vals["clarity"] > 60:
            strengths.append(f"{topic}: Well explained with good depth and clarity.")
        if vals["depth"] < 40:
            weaknesses.append(f"{topic}: Needs deeper explanation.")
            suggestions.append(f"Provide more examples and explanations for {topic}.")
        if vals["clarity"] < 40:
            weaknesses.append(f"{topic}: Explanation is unclear; consider simpler language and structure.")
            suggestions.append(f"Break {topic} into smaller steps and provide definitions.")

    overall_score = int(np.mean(topic_scores)) if topic_scores else 0

    # student notes (simple extractive summary)
    # Select top sentences by similarity to topics
    student_summary = []
    exam_points = []
    missing_important_points = []

    # pick top 5 sentences with highest maximum similarity to topics
    if sent_embs is not None and topic_embs is not None:
        sims_matrix = util.cos_sim(topic_embs, sent_embs).cpu().numpy()
        max_per_sentence = sims_matrix.max(axis=0)
        top_idx = np.argsort(-max_per_sentence)[:7]
        for idx in top_idx:
            if idx < len(sentences):
                student_summary.append(sentences[int(idx)].strip())

    # exam points: take first sentences of topics that are covered or partially covered
    for t in covered + partial:
        ev = topic_analysis[t]["evidence"]
        if ev:
            exam_points.append(ev[0])

    for t in not_covered:
        missing_important_points.append(t)

    result = {
        "presenter": presenter,
        "transcript_text": transcript_text,
        "covered_topics": covered,
        "partially_covered": partial,
        "not_covered": not_covered,
        "coverage_percentage": coverage_percentage,
        "topic_analysis": topic_analysis,
        "scores": {
            "novelty": novelty,
            "avg_topic_score": int(np.mean(topic_scores)) if topic_scores else 0,
            "weights": weights
        },
        "teacher_report": {
            "overall_score": overall_score,
            "strengths": strengths,
            "weaknesses": weaknesses,
            "suggestions": suggestions
        },
        "student_notes": {
            "summary": student_summary,
            "exam_points": exam_points,
            "definitions": [],  # advanced: extract with regex or LLM later
            "missing_important_points": missing_important_points
        },
        "metadata": {
            "n_topics": len(topics),
            "n_sentences": len(sentences)
        }
    }

    return result
