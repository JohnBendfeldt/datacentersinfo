"""Unit tests for domain sentiment and community-topic classification."""

from atlas_pipeline.sentiment import classify_text


def test_resistant_complaint_post():
    score, label, topics = classify_text(
        "Virginia residents protest data center moratorium delay over noise and skyrocketing electric bills",
        "Neighbors say diesel generators and cooling hum ruin sleep while utility rates rise.",
    )
    assert score < -0.35
    assert label == "resistant"
    assert "power_bills" in topics
    assert "noise_light" in topics
    assert "moratorium_ban" in topics


def test_welcoming_economic_news():
    score, label, topics = classify_text(
        "County unanimously approves data center campus bringing high-paying construction jobs and tax revenue",
        "School funding and economic development officials celebrate groundbreaking.",
    )
    assert score > 0.35
    assert label == "welcoming"
    assert "jobs_tax_revenue" in topics


def test_neutral_announcement():
    score, label, topics = classify_text(
        "Tech company leases colocation racks in metropolitan industrial park",
    )
    assert -0.25 <= score <= 0.25
    assert label == "mixed"
    assert len(topics) >= 1


def test_approved_moratorium_pause_is_resistant():
    score, label, topics = classify_text(
        "Loudoun Supervisors Approve 12-Month Data Center Pause",
    )
    assert score < -0.35
    assert label == "resistant"
    assert "moratorium_ban" in topics


def test_grid_and_application_pauses_are_resistant():
    for headline in [
        "Loudoun County pauses new data center applications for a year",
        "Sweden Suspends Approval of New Data Center Grid Connections",
        "Norway pauses data center grid connections until 2027",
        "Concerns raised over data center tax revenue in Virginia",
        "Spain's Data Center Rules: Approved Nov. 20, Now at Risk",
    ]:
        score, label, _ = classify_text(headline)
        assert score < -0.18, f"Expected resistant score for: {headline} (got {score})"
        assert label == "resistant", f"Expected resistant label for: {headline} (got {label})"


def test_negated_support_is_not_welcoming():
    score, label, _ = classify_text("You can't support Helsinki data centers from New Jersey")
    assert label != "welcoming"
    assert score <= 0.0


def test_major_investment_announcement_is_welcoming():
    score, label, topics = classify_text(
        "Cloud provider to invest $5 billion in new clean energy data center campus",
    )
    assert score >= 0.18
    assert label == "welcoming"
    assert "jobs_tax_revenue" in topics


