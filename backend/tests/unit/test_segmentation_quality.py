"""Unit tests for the deterministic segmentation-quality diagnostic
(M3-C workstream D, docs/m3/29).

Pure-function tests: no DB, no network, synthetic text only. Each
signal (U1–U10) has a positive and a negative case; the band rules
and the "no completeness percentage" rule are asserted directly.
Thresholds under test (set in writing before measuring, docs/m3/29
§2): U2 fires at >= 3x the document's median clause length or
sentence count, assessed only with >= 4 clauses.
"""

from app.services.segmentation_quality import (
    ClauseInput,
    diagnose,
)


def _clause(
    ordinal: int,
    text: str,
    *,
    start: int = 0,
    clause_type: str = "confidentiality",
    confidence: str = "high",
    heading: str | None = None,
    number: str | None = None,
    start_page: int = 1,
    end_page: int | None = None,
    ambiguous: bool = False,
) -> ClauseInput:
    return ClauseInput(
        ordinal=ordinal,
        clause_number=number,
        heading=heading,
        clause_type=clause_type,
        text_content=text,
        start_char=start,
        end_char=start + len(text),
        start_page=start_page,
        end_page=end_page if end_page is not None else start_page,
        classification_confidence=confidence,
        ambiguous=ambiguous,
    )


def _signal(report, signal: str):
    return next(s for s in report.signals if s.signal == signal)


def _clean_doc() -> tuple[str, tuple[tuple[int, int], ...], list[ClauseInput]]:
    """Two numbered single-sentence clauses, no joints, no weak
    lines, one page: the clean shape the diagnostic must call ok."""
    text = (
        "1. Confidentiality\nEach party shall keep information secret.\n\n"
        "2. Term\nThis agreement shall remain in effect for two years."
    )
    c1 = "1. Confidentiality\nEach party shall keep information secret."
    c2 = "2. Term\nThis agreement shall remain in effect for two years."
    clauses = [
        _clause(0, c1, start=0, number="1", heading="Confidentiality"),
        _clause(1, c2, start=len(c1) + 2, number="2", heading="Term"),
    ]
    return text, ((1, 0),), clauses


def test_clean_document_is_ok_with_no_findings():
    text, starts, clauses = _clean_doc()
    report = diagnose(text, starts, clauses, "m2c-rules-2")
    assert report.quality_band == "ok"
    assert report.clause_count == 2
    assert report.classifier_version == "m2c-rules-2"
    assert report.total_findings == 0
    assert all(s.count == 0 for s in report.signals)
    assert report.heading_line_count == 2


def test_diagnose_is_deterministic():
    text, starts, clauses = _clean_doc()
    first = diagnose(text, starts, clauses, "m2c-rules-2")
    second = diagnose(text, starts, clauses, "m2c-rules-2")
    assert first == second


def test_no_completeness_percentage_anywhere():
    """No denominator exists: no percent sign may appear in any
    string the diagnostic emits."""
    text, starts, clauses = _clean_doc()
    report = diagnose(text, starts, clauses, "m2c-rules-2")
    assert "%" not in report.limitation_statement
    for signal in report.signals:
        assert "%" not in signal.detail
        assert "%" not in signal.title


def test_empty_document_is_incomplete_signals():
    report = diagnose("", ((1, 0),), [], None)
    assert report.quality_band == "incomplete-signals"
    assert report.clause_count == 0
    assert report.classifier_version is None
    assert "not been segmented" in report.limitation_statement


def test_unsegmented_version_is_incomplete_signals():
    text = "MUTUAL NON-DISCLOSURE AGREEMENT\nSome preamble text here."
    report = diagnose(text, ((1, 0),), [], None)
    assert report.quality_band == "incomplete-signals"
    assert report.total_findings == 0


def test_u1_clean_joint_inside_a_clause():
    """Two sentences on consecutive single-newline lines inside one
    clause: the joint may be a merged provision (audit S1)."""
    c1 = (
        "1. Confidentiality\n"
        "Each party shall keep information secret.\n"
        "The receiving party must not disclose it to any other person."
    )
    text = c1 + "\n\n2. Term\nThis agreement shall remain in effect for two years."
    clauses = [
        _clause(0, c1, start=0, number="1", heading="Confidentiality"),
        _clause(
            1,
            "2. Term\nThis agreement shall remain in effect for two years.",
            start=len(c1) + 2,
            number="2",
            heading="Term",
        ),
    ]
    report = diagnose(text, ((1, 0),), clauses, "m2c-rules-2")
    assert report.quality_band == "uncertain"
    u1 = _signal(report, "U1")
    assert u1.count == 1
    assert u1.evidence[0].clause_ordinal == 0
    assert u1.evidence[0].page == 1


def test_u1_mid_sentence_wrap_is_not_a_joint():
    """A wrapped line that does not end with terminal punctuation
    is a wrap, not a clean joint."""
    c1 = "1. Confidentiality\nEach party shall keep information\nsecret for two years."
    text = c1
    report = diagnose(text, ((1, 0),), [_clause(0, c1, number="1")], "m2c-rules-2")
    assert _signal(report, "U1").count == 0


def test_u2_long_region_is_a_ratio_not_a_fixed_cut():
    """Five clauses: four short (~40 chars), one ~3x the median
    length. The long one fires U2 with its ratio in the evidence."""
    short = "1. Term\nThis agreement lasts two years."
    texts = [
        short,
        "2. Payment\nThe fee is due monthly.",
        "3. Notices\nNotices must be in writing.",
        "4. Term\nThe term renews each year.",
        "5. Confidentiality\nEach party shall keep information secret. "
        "The receiving party must not disclose it. "
        "Disclosure is allowed when required by law. "
        "The duty survives for five years after the end.",
    ]
    joined = "\n\n".join(texts)
    clauses = []
    offset = 0
    for i, t in enumerate(texts):
        clauses.append(_clause(i, t, start=offset, number=str(i + 1)))
        offset += len(t) + 2
    report = diagnose(joined, ((1, 0),), clauses, "m2c-rules-2")
    u2 = _signal(report, "U2")
    assert u2.count == 1
    assert u2.evidence[0].clause_ordinal == 4
    assert "3." in u2.evidence[0].detail or "ratio" in u2.evidence[0].detail
    assert report.quality_band == "uncertain"


def test_u2_not_assessed_with_fewer_than_four_clauses():
    text, starts, clauses = _clean_doc()
    report = diagnose(text, starts, clauses, "m2c-rules-2")
    u2 = _signal(report, "U2")
    assert u2.count == 0
    assert u2.note is not None
    assert "at least 4" in u2.note


def test_u3_all_caps_heading_with_a_single_clause_beneath_it():
    """The frozen failure's shape: one clause under an ALL-CAPS
    heading, with a clean joint inside it."""
    c1 = (
        "CONFIDENTIALITY\n"
        "Each party shall keep information secret.\n"
        "The receiving party must not disclose it to any other person."
    )
    text = c1
    clauses = [_clause(0, c1, heading="CONFIDENTIALITY")]
    report = diagnose(text, ((1, 0),), clauses, "m2c-rules-2")
    u3 = _signal(report, "U3")
    assert u3.count == 1
    assert u3.evidence[0].clause_ordinal == 0
    assert "CONFIDENTIALITY" in u3.evidence[0].detail


def test_u3_all_caps_heading_without_joints_does_not_fire():
    c1 = "CONFIDENTIALITY\nEach party shall keep information secret."
    report = diagnose(c1, ((1, 0),), [_clause(0, c1, heading="CONFIDENTIALITY")], "m2c-rules-2")
    assert _signal(report, "U3").count == 0


def test_u4_unrecognised_heading_shaped_line():
    """An ALL-CAPS line inside a clause that starts no clause: the
    segmenter declined to split there."""
    c1 = (
        "1. General\n"
        "The parties agree as follows.\n"
        "CONFIDENTIALITY\n"
        "Each party shall keep information secret."
    )
    text = c1
    clauses = [_clause(0, c1, number="1", heading="General")]
    report = diagnose(text, ((1, 0),), clauses, "m2c-rules-2")
    u4 = _signal(report, "U4")
    assert u4.count == 1
    assert u4.evidence[0].detail == "CONFIDENTIALITY"
    assert u4.evidence[0].clause_ordinal is None


def test_u5_page_break_inside_a_clause():
    c1 = "1. Term\nThis agreement shall remain in effect for two years."
    c2 = "2. Payment\nThe fee is due on the first day of each month."
    text = c1 + "\n" + c2  # page 1 text ends "\n"; separator adds the second
    clauses = [
        _clause(0, c1, start=0, number="1", start_page=1, end_page=1),
        _clause(1, c2, start=len(c1) + 1, number="2", start_page=1, end_page=2),
    ]
    report = diagnose(text, ((1, 0), (2, len(c1) + 1)), clauses, "m2c-rules-2")
    u5 = _signal(report, "U5")
    assert u5.count == 1
    assert u5.evidence[0].clause_ordinal == 1
    assert "1–2" in u5.evidence[0].detail


def test_u6_u7_weak_boundary_line_inside_a_clause():
    """A bare number line inside a clause: a split the segmenter
    considered and refused (U7), keeping the region whole (U6)."""
    c1 = (
        "1. Term\n"
        "This agreement shall remain in effect for two years.\n"
        "2.\n"
        "The term renews automatically each year."
    )
    text = c1
    clauses = [_clause(0, c1, number="1", heading="Term")]
    report = diagnose(text, ((1, 0),), clauses, "m2c-rules-2")
    u7 = _signal(report, "U7")
    assert u7.count == 1
    assert u7.evidence[0].detail == "2."
    u6 = _signal(report, "U6")
    assert u6.count == 1
    assert u6.evidence[0].clause_ordinal == 0


def test_u6_supplied_ambiguous_flag_counts_without_a_weak_line():
    """The workstream-C interface: a per-clause ambiguous flag
    fires U6 even when no weak line can be recomputed from text."""
    c1 = "1. Term\nThis agreement shall remain in effect for two years."
    clauses = [_clause(0, c1, number="1", ambiguous=True)]
    report = diagnose(c1, ((1, 0),), clauses, "m2c-rules-2")
    assert _signal(report, "U6").count == 1
    assert _signal(report, "U7").count == 0


def test_u4_attached_subclause_line_is_recognised():
    """A sub-clause line under an attached section heading starts
    its clause at the heading line, so the sub-clause's own line
    sits inside the span — it IS a boundary, not an unrecognised
    heading (gold-NDA regression)."""
    c1 = '1. DEFINITIONS\n1.1 "Confidential Information" means all information.'
    clauses = [_clause(0, c1, number="1.1", heading="DEFINITIONS")]
    report = diagnose(c1, ((1, 0),), clauses, "m2c-rules-2")
    assert _signal(report, "U4").count == 0


def test_u4_lowercase_rest_numbered_line_is_not_heading_shaped():
    """A wrapped continuation line that starts with a digit and a
    lowercase rest ("12 months. After that, ...") is body text,
    not a heading shape (gold-supply regression)."""
    c1 = (
        "1. Prices\n"
        "Prices are fixed for the first\n"
        "12 months. After that, the Supplier may adjust prices once per year."
    )
    clauses = [_clause(0, c1, number="1", heading="Prices")]
    report = diagnose(c1, ((1, 0),), clauses, "m2c-rules-2")
    assert _signal(report, "U4").count == 0


def test_u7_quoted_term_line_is_not_weak():
    """A numbered line whose rest begins with a quoted defined term
    IS a boundary, never a weak line (gold-NDA regression)."""
    c1 = '1. DEFINITIONS\n1.1 "Confidential Information" means all information.'
    clauses = [_clause(0, c1, number="1.1", heading="DEFINITIONS")]
    report = diagnose(c1, ((1, 0),), clauses, "m2c-rules-2")
    assert _signal(report, "U7").count == 0
    assert _signal(report, "U6").count == 0


def test_u6_bare_number_on_last_line_is_not_a_failed_split():
    """The segmenter's own rule: a bare number on the region's last
    line is a wrapped sentence fragment, not a failed split."""
    c1 = "1. Term\nThis agreement ends under clause\n4."
    text = c1
    clauses = [_clause(0, c1, number="1", heading="Term")]
    report = diagnose(text, ((1, 0),), clauses, "m2c-rules-2")
    assert _signal(report, "U7").count == 0
    assert _signal(report, "U6").count == 0


def test_u7_duplicate_top_level_number():
    """A repeated top-level number inside a clause: the duplicate
    boundary was dropped, so the heading line sits inside the
    previous clause."""
    c1 = (
        "1. Term\n"
        "This agreement shall remain in effect for two years.\n"
        "1. Renewal\n"
        "The term renews automatically each year."
    )
    text = c1
    clauses = [_clause(0, c1, number="1", heading="Term")]
    report = diagnose(text, ((1, 0),), clauses, "m2c-rules-2")
    assert _signal(report, "U7").count == 1
    assert _signal(report, "U6").count == 1


def test_u8_other_low_multi_sentence():
    c1 = (
        "1. General Notes\n"
        "The parties met in March. They discussed the schedule. "
        "No decision was recorded at that meeting."
    )
    clauses = [_clause(0, c1, number="1", clause_type="other", confidence="low")]
    report = diagnose(c1, ((1, 0),), clauses, "m2c-rules-2")
    u8 = _signal(report, "U8")
    assert u8.count == 1
    assert "3 sentences" in u8.evidence[0].detail


def test_u8_single_sentence_other_does_not_fire():
    c1 = "1. General Notes\nThe parties met in March."
    clauses = [_clause(0, c1, number="1", clause_type="other", confidence="low")]
    report = diagnose(c1, ((1, 0),), clauses, "m2c-rules-2")
    assert _signal(report, "U8").count == 0


def test_u9_heading_like_block_inside_a_clause():
    """DOCX shape: a heading-like blank-line block after the first
    block produced no synthetic boundary."""
    c1 = (
        "1. General\n"
        "The parties agree as follows.\n\n"
        "ENDING THE AGREEMENT\n\n"
        "The Customer may end this agreement by giving 30 days notice."
    )
    text = c1
    clauses = [_clause(0, c1, number="1", heading="General")]
    report = diagnose(text, ((1, 0),), clauses, "m2c-rules-2")
    u9 = _signal(report, "U9")
    assert u9.count == 1
    assert u9.evidence[0].detail == "ENDING THE AGREEMENT"


def test_u10_same_label_paragraph_pair_guard_declined():
    """DOCX shape under m2c-rules-2: two clean-sentence paragraphs
    in one numbered clause that classify to the same label — the
    different-provision guard declined, so they stayed whole."""
    c1 = (
        "1. Renewal\n"
        "This agreement will renew automatically for further periods "
        "of one year each.\n\n"
        "This agreement will renew automatically for further periods "
        "of two years each unless notice is given."
    )
    text = c1
    clauses = [_clause(0, c1, number="1", heading="Renewal")]
    report = diagnose(text, ((1, 0),), clauses, "m2c-rules-2")
    u10 = _signal(report, "U10")
    assert u10.count == 1
    assert "renewal" in u10.evidence[0].detail


def test_u10_different_provision_blocks_do_not_fire():
    """Two clean-sentence paragraphs that ARE different provisions
    would have been split — no U10 finding."""
    c1 = (
        "1. General\n"
        "This agreement will renew automatically for further periods "
        "of one year each.\n\n"
        "The Customer must pay the fee of 100 dollars each month on "
        "the first day of the month by invoice."
    )
    text = c1
    clauses = [_clause(0, c1, number="1", heading="General")]
    report = diagnose(text, ((1, 0),), clauses, "m2c-rules-2")
    assert _signal(report, "U10").count == 0


def test_u9_clause_prefix_block_is_heading_like():
    """A "Clause 1: General Provisions" block is heading-like: the
    prefix is stripped before the sentence test (docs/m3/28 §5
    deviation, mirrored here)."""
    c1 = (
        "1. General\n"
        "The parties agree as follows.\n\n"
        "Clause 1: General Provisions\n\n"
        "The Customer may end this agreement by giving 30 days notice."
    )
    text = c1
    clauses = [_clause(0, c1, number="1", heading="General")]
    report = diagnose(text, ((1, 0),), clauses, "m2c-rules-2")
    u9 = _signal(report, "U9")
    assert u9.count == 1
    assert u9.evidence[0].detail == "Clause 1: General Provisions"


def test_u10_empty_interior_block_does_not_raise():
    """A doubled blank line inside a clause (an empty interior
    block) has no joint to test: U10 skips it instead of raising
    (docs/m3/28 §5 deviation, mirrored here)."""
    c1 = (
        "1. Renewal\n"
        "This agreement will renew automatically.\n\n\n\n"
        "This agreement will renew automatically again."
    )
    text = c1
    clauses = [_clause(0, c1, number="1", heading="Renewal")]
    report = diagnose(text, ((1, 0),), clauses, "m2c-rules-2")
    assert _signal(report, "U10").count == 0
    assert report.quality_band in ("ok", "uncertain")


def test_flags_supplied_for_v3_are_authoritative():
    """Workstream-C interface: for a m2c-rules-3 segmentation, a
    supplied per-clause flag fires its signal even when the text
    recomputation finds nothing."""
    c1 = "1. Confidentiality\nEach party shall keep information secret."
    clauses = [
        ClauseInput(
            ordinal=0,
            clause_number="1",
            heading="Confidentiality",
            clause_type="confidentiality",
            text_content=c1,
            start_char=0,
            end_char=len(c1),
            start_page=1,
            end_page=1,
            classification_confidence="high",
            uncertainty_flags=("U1",),
        )
    ]
    report = diagnose(c1, ((1, 0),), clauses, "m2c-rules-3")
    u1 = _signal(report, "U1")
    assert u1.count == 1
    assert u1.evidence[0].clause_ordinal == 0
    assert "Flagged by the segmenter" in u1.evidence[0].detail
    assert report.quality_band == "uncertain"


def test_flags_empty_for_v3_override_recomputation():
    """A supplied empty flag tuple for m2c-rules-3 means the
    segmenter assessed the clause and found nothing: a joint the
    text recomputation would flag is overridden away, and the
    signal records that the flags took precedence."""
    c1 = (
        "1. Confidentiality\n"
        "Each party shall keep information secret.\n"
        "The receiving party must not disclose it to any other person."
    )
    clauses = [
        ClauseInput(
            ordinal=0,
            clause_number="1",
            heading="Confidentiality",
            clause_type="confidentiality",
            text_content=c1,
            start_char=0,
            end_char=len(c1),
            start_page=1,
            end_page=1,
            classification_confidence="high",
            uncertainty_flags=(),
        )
    ]
    report = diagnose(c1, ((1, 0),), clauses, "m2c-rules-3")
    u1 = _signal(report, "U1")
    assert u1.count == 0
    assert u1.note is not None
    assert "take precedence" in u1.note


def test_flags_ignored_for_older_classifier_versions():
    """Supplied flags for a version that computes none are ignored:
    the recomputation decides."""
    c1 = "1. Confidentiality\nEach party shall keep information secret."
    clauses = [
        ClauseInput(
            ordinal=0,
            clause_number="1",
            heading="Confidentiality",
            clause_type="confidentiality",
            text_content=c1,
            start_char=0,
            end_char=len(c1),
            start_page=1,
            end_page=1,
            classification_confidence="high",
            uncertainty_flags=("U1",),
        )
    ]
    report = diagnose(c1, ((1, 0),), clauses, "m2c-rules-2")
    assert _signal(report, "U1").count == 0
    assert report.quality_band == "ok"


def test_flags_absent_keeps_recomputation_for_v3():
    """No supplied flags (``None`` — the endpoint case, where no
    flags are persisted) keeps the recomputation, including for a
    m2c-rules-3 segmentation."""
    c1 = (
        "1. Confidentiality\n"
        "Each party shall keep information secret.\n"
        "The receiving party must not disclose it to any other person."
    )
    clauses = [_clause(0, c1, number="1", heading="Confidentiality")]
    report = diagnose(c1, ((1, 0),), clauses, "m2c-rules-3")
    assert _signal(report, "U1").count == 1


def test_u10_not_assessed_for_older_classifier_versions():
    """The same-label guard exists only in m2c-rules-2; older
    versions report the signal as not assessed, not as zero."""
    c1 = (
        "1. Renewal\n"
        "This agreement will renew automatically.\n\n"
        "This agreement will renew automatically again."
    )
    clauses = [_clause(0, c1, number="1", heading="Renewal")]
    report = diagnose(c1, ((1, 0),), clauses, "m2c-rules-1")
    u10 = _signal(report, "U10")
    assert u10.count == 0
    assert u10.note is not None
    assert "m2c-rules-2" in u10.note


def test_unknown_classifier_version_is_reported_not_rejected():
    """The diagnostic consumes segmentation output, not version
    internals: an unknown stored version is carried through."""
    text, starts, clauses = _clean_doc()
    report = diagnose(text, starts, clauses, "m2c-rules-99")
    assert report.quality_band == "ok"
    assert report.classifier_version == "m2c-rules-99"


def test_all_ten_signals_present_in_order():
    text, starts, clauses = _clean_doc()
    report = diagnose(text, starts, clauses, "m2c-rules-2")
    assert [s.signal for s in report.signals] == [f"U{i}" for i in range(1, 11)]
    assert all(s.title for s in report.signals)
    assert all(s.detail for s in report.signals)
