# app.py
import json
import os
import tempfile
import subprocess
import time

import altair as alt
import pandas as pd
import streamlit as st
import streamlit.components.v1 as components

from analyzer import analyze_classroom, transcribe_video_path

st.set_page_config(
    page_title="AI-Driven Seminar Evaluation System",
    page_icon="📘",
    layout="wide",
)

# (keep your existing CSS here; omitted for brevity - use your current CSS block)

st.title("AI-Driven Seminar Evaluation System")
st.caption("Objective, fast, and intelligent assessment of student presentations.")

with st.sidebar:
    st.header("Inputs")
    presenter_name = st.text_input("Presenter name (optional)")
    syllabus_text = st.text_area(
        "Syllabus topics (one per line)",
        height=150,
        placeholder="Topic 1\nTopic 2\nTopic 3",
    )
    transcript_text = st.text_area(
        "Transcript text (paste or transcribe below)",
        height=180,
        placeholder="Paste the seminar transcript here, or use the video uploader below...",
        key="transcript_text",
    )

    uploaded_video = st.file_uploader("Upload presentation video (mp4/mov)", type=["mp4", "mov", "m4v"])
    st.markdown("**Or record voice and transcribe (browser-based):**")
    components.html("""
    <div style="margin: 0.4rem 0;">
      <p style="font-size:0.9rem;color:#6b7280;">(Use the Start Recording button to fill the transcript box automatically.)</p>
    </div>
    """, height=40)

    st.markdown("---")
    st.subheader("Scoring weights (adjust as desired)")
    w_depth = st.slider("Depth weight", min_value=0, max_value=100, value=30)
    w_clarity = st.slider("Clarity weight", min_value=0, max_value=100, value=35)
    w_examples = st.slider("Examples weight", min_value=0, max_value=100, value=35)

    st.markdown("---")
    st.write("Advanced thresholds (optional)")
    sim_cover = st.slider("Similarity threshold for COVERED", 0.5, 0.95, 0.70)
    sim_partial = st.slider("Similarity threshold for PARTIAL", 0.2, 0.7, 0.40)

    run = st.button("Analyze Seminar", use_container_width=True)

if run:
    if uploaded_video and not transcript_text.strip():
        # Save to temp file and transcribe
        tfile = tempfile.NamedTemporaryFile(delete=False, suffix=os.path.splitext(uploaded_video.name)[1])
        tfile.write(uploaded_video.read())
        tfile.flush()
        st.info("Transcribing uploaded video (this may take a minute)...")
        start = time.time()
        try:
            transcript_text = transcribe_video_path(tfile.name)
            st.success("Transcription complete — transcript inserted.")
        except Exception as e:
            st.error(f"Transcription failed: {e}")
        finally:
            try:
                tfile.close()
            except:
                pass

    if not syllabus_text.strip() or not transcript_text.strip():
        st.error("Please provide syllabus topics and transcript text (or upload a video to transcribe).")
    else:
        weights = {"depth": w_depth, "clarity": w_clarity, "examples": w_examples}
        thresholds = {"cover": sim_cover, "partial": sim_partial}
        result = analyze_classroom(
            syllabus_text=syllabus_text,
            transcript_text=transcript_text,
            presenter=presenter_name,
            weights=weights,
            thresholds=thresholds,
        )

        # Top metrics
        total_topics = (
            len(result.get("covered_topics", []))
            + len(result.get("partially_covered", []))
            + len(result.get("not_covered", []))
        ) or 1

        m1, m2, m3, m4 = st.columns([1, 1, 1, 1])
        with m1:
            st.metric("Coverage", f"{result.get('coverage_percentage', 0)}%")
        with m2:
            st.metric("Topics fully covered", f"{len(result.get('covered_topics', []))} / {total_topics}")
        with m3:
            st.metric("Novelty", f"{result.get('scores', {}).get('novelty', 0):.0f}/100")
        with m4:
            st.metric("Overall seminar score", f"{result.get('teacher_report', {}).get('overall_score', 0):.0f}/100")

        tab_coverage, tab_topics, tab_student = st.tabs(
            ["Coverage overview", "Topic details", "Student report"]
        )

        with tab_coverage:
            st.subheader("Coverage breakdown")
            coverage_counts = pd.DataFrame(
                {
                    "Status": [
                        "Covered",
                        "Partially covered",
                        "Not covered",
                    ],
                    "Count": [
                        len(result.get("covered_topics", [])),
                        len(result.get("partially_covered", [])),
                        len(result.get("not_covered", [])),
                    ],
                }
            )
            pie = (
                alt.Chart(coverage_counts)
                .mark_arc(innerRadius=50)
                .encode(
                    theta="Count:Q",
                    color=alt.Color(
                        "Status:N",
                        scale=alt.Scale(range=["#1a73e8", "#fbbc04", "#ea4335"]),
                    ),
                    tooltip=["Status", "Count"],
                )
            )
            st.altair_chart(pie, use_container_width=True)

            st.subheader("Topics by status")
            topics_status = []
            for t in result.get("covered_topics", []):
                topics_status.append({"Topic": t, "Status": "Covered"})
            for t in result.get("partially_covered", []):
                topics_status.append({"Topic": t, "Status": "Partially covered"})
            for t in result.get("not_covered", []):
                topics_status.append({"Topic": t, "Status": "Not covered"})

            if topics_status:
                st.dataframe(pd.DataFrame(topics_status), use_container_width=True, hide_index=True)
            else:
                st.write("No topics provided yet.")

        with tab_topics:
            st.subheader("Per-topic scores")
            rows = []
            for topic, scores in result.get("topic_analysis", {}).items():
                rows.append({
                    "Topic": topic,
                    "Depth": scores.get("depth", 0),
                    "Clarity": scores.get("clarity", 0),
                    "Examples": scores.get("examples", 0),
                    "Evidence": scores.get("evidence", "")
                })
            if rows:
                df_scores = pd.DataFrame(rows)
                st.dataframe(df_scores.set_index("Topic"), use_container_width=True)
            else:
                st.write("No topic analysis available.")

        with tab_student:
            st.subheader("Student report")
            tr = result.get("teacher_report", {})
            st.markdown(f"**Presenter:** {result.get('presenter', '')}")
            st.metric("Overall Score", f"{tr.get('overall_score', 0):.0f}/100")
            st.markdown("**Strengths**")
            for s in tr.get("strengths", []):
                st.markdown(f"- {s}")
            st.markdown("**Weaknesses**")
            for w in tr.get("weaknesses", []):
                st.markdown(f"- {w}")
            st.markdown("**Suggestions**")
            for sug in tr.get("suggestions", []):
                st.markdown(f"- {sug}")

        # Download buttons
        st.download_button("Download JSON report", data=json.dumps(result, indent=2).encode("utf-8"),
                           file_name="seminar_report.json", mime="application/json")
        st.download_button("Download transcript (.txt)", data=result.get("transcript_text", "").encode("utf-8"),
                           file_name="transcript.txt", mime="text/plain")

else:
    st.info("Enter the syllabus and transcript on the left, or upload a video, then click **Analyze Seminar**.")
