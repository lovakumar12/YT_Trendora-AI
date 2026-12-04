"""Stateless PDF and CSV report generation persisted in PostgreSQL reports table."""

from __future__ import annotations

import csv
from io import BytesIO, StringIO
import uuid

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import getSampleStyleSheet
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle
from sqlalchemy.orm import Session

from app.db.models import Analysis, Report
from app.services.analytics_service import build_analytics_dashboard


def generate_csv_report(db: Session, analysis: Analysis, user_id: uuid.UUID | None) -> Report:
    dashboard = build_analytics_dashboard(db, analysis)
    buf = StringIO()
    writer = csv.writer(buf)

    writer.writerow(["YouTube Insight AI — Analysis Export"])
    writer.writerow(["Analysis Title", dashboard.title])
    writer.writerow(["Domain Preset", dashboard.domain_preset])
    writer.writerow(["Videos Sampled", dashboard.sample_size_videos])
    writer.writerow(["Comments Collected", dashboard.sample_size_comments])
    writer.writerow(["Audience Denominator", dashboard.classification_denominator_audience])
    writer.writerow(["Creator Denominator", dashboard.classification_denominator_creator])
    writer.writerow(["Methodology Note", dashboard.methodology_note])
    writer.writerow([])

    writer.writerow(["--- Sentiment Summary ---"])
    writer.writerow(["Subject", "Positive %", "Negative %", "Neutral %", "Mixed %", "Uncertain %", "Total"])
    for name, b in [("Creator", dashboard.creator_sentiment), ("Audience", dashboard.audience_sentiment)]:
        writer.writerow([name, b.positive_pct, b.negative_pct, b.neutral_pct, b.mixed_pct, b.uncertain_pct, b.total])
    writer.writerow([])

    writer.writerow(["--- Topics ---"])
    writer.writerow(["Topic", "Frequency", "Description"])
    for t in dashboard.topics:
        writer.writerow([t.topic, t.frequency, t.description])
    writer.writerow([])

    writer.writerow(["--- Aspect Sentiments ---"])
    writer.writerow(["Aspect", "Target", "Positive", "Negative", "Neutral", "Mixed", "Uncertain", "Total"])
    for a in dashboard.aspects:
        writer.writerow([
            a.aspect, a.target, a.positive_count, a.negative_count,
            a.neutral_count, a.mixed_count, a.uncertain_count, a.total_mentions,
        ])
    writer.writerow([])

    writer.writerow(["--- Video Comparisons ---"])
    writer.writerow(["YouTube ID", "Title", "Channel", "Creator Sentiment", "Audience Pos %", "Audience Neg %", "Audience Total"])
    for v in dashboard.video_comparisons:
        writer.writerow([
            v.youtube_video_id,
            v.title,
            v.channel_title or "",
            v.creator_sentiment or "n/a",
            v.audience_breakdown.positive_pct,
            v.audience_breakdown.negative_pct,
            v.audience_breakdown.total,
        ])

    data = buf.getvalue().encode("utf-8-sig")
    filename = f"youtube-insight-{analysis.id}.csv"
    report = Report(
        analysis_id=analysis.id,
        created_by=user_id,
        format="csv",
        filename=filename,
        content_type="text/csv; charset=utf-8",
        size_bytes=len(data),
        content_bytes=data,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report


def generate_pdf_report(db: Session, analysis: Analysis, user_id: uuid.UUID | None) -> Report:
    dashboard = build_analytics_dashboard(db, analysis)
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=letter, title=f"YouTube Insight AI - {dashboard.title}")
    styles = getSampleStyleSheet()
    story = []

    story.append(Paragraph(f"YouTube Insight AI — Intelligence Report", styles["Title"]))
    story.append(Paragraph(f"<b>Analysis:</b> {dashboard.title}", styles["Heading2"]))
    story.append(
        Paragraph(
            f"<b>Domain:</b> {dashboard.domain_preset} | <b>Videos:</b> {dashboard.sample_size_videos} "
            f"| <b>Comments:</b> {dashboard.sample_size_comments}",
            styles["Normal"],
        )
    )
    story.append(Paragraph(f"<i>{dashboard.methodology_note}</i>", styles["Normal"]))
    story.append(Spacer(1, 12))

    if dashboard.ai_insight:
        story.append(Paragraph("Executive Summary", styles["Heading2"]))
        story.append(Paragraph(dashboard.ai_insight.get("executive_summary", ""), styles["Normal"]))
        story.append(Spacer(1, 10))

    story.append(Paragraph("Creator vs. Audience Sentiment (%)", styles["Heading2"]))
    s_table = Table(
        [
            ["Subject", "Positive %", "Negative %", "Neutral %", "Mixed %", "Uncertain %", "N"],
            [
                "Creator",
                dashboard.creator_sentiment.positive_pct,
                dashboard.creator_sentiment.negative_pct,
                dashboard.creator_sentiment.neutral_pct,
                dashboard.creator_sentiment.mixed_pct,
                dashboard.creator_sentiment.uncertain_pct,
                dashboard.creator_sentiment.total,
            ],
            [
                "Audience",
                dashboard.audience_sentiment.positive_pct,
                dashboard.audience_sentiment.negative_pct,
                dashboard.audience_sentiment.neutral_pct,
                dashboard.audience_sentiment.mixed_pct,
                dashboard.audience_sentiment.uncertain_pct,
                dashboard.audience_sentiment.total,
            ],
        ]
    )
    s_table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0f172a")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                ("FONTSIZE", (0, 0), (-1, -1), 9),
            ]
        )
    )
    story.append(s_table)
    story.append(Spacer(1, 12))

    if dashboard.topics:
        story.append(Paragraph("Major Topics", styles["Heading2"]))
        for t in dashboard.topics[:10]:
            story.append(Paragraph(f"• <b>{t.topic}</b> (mentions: {t.frequency}): {t.description}", styles["Normal"]))
        story.append(Spacer(1, 10))

    if dashboard.aspects:
        story.append(Paragraph("Aspect-Based Sentiment", styles["Heading2"]))
        a_rows = [["Aspect", "Target", "Pos", "Neg", "Neu", "Mix", "Total"]]
        for a in dashboard.aspects[:15]:
            a_rows.append([
                a.aspect, a.target, a.positive_count, a.negative_count,
                a.neutral_count, a.mixed_count, a.total_mentions,
            ])
        a_table = Table(a_rows)
        a_table.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1e293b")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("GRID", (0, 0), (-1, -1), 0.5, colors.grey),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                ]
            )
        )
        story.append(a_table)

    doc.build(story)
    data = buf.getvalue()
    filename = f"youtube-insight-{analysis.id}.pdf"
    report = Report(
        analysis_id=analysis.id,
        created_by=user_id,
        format="pdf",
        filename=filename,
        content_type="application/pdf",
        size_bytes=len(data),
        content_bytes=data,
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    return report
