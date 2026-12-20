from datetime import datetime, timezone
from jobhunter.models import Job
from jobhunter.entry import experience_evidence, experience_label
from demo.app import shortlist

def job(text, title="AI Engineer"):
    return Job("lever","Example","1",title,"https://jobs.lever.co/example/1","Pune, India",datetime.now(timezone.utc),text)

def test_numeric_ranges_months_and_zero():
    e=experience_evidence(job("Work experience: 0–2 years."))
    assert e["kind"]=="explicit" and e["minimum_months"]==0 and e["maximum_months"]==24
    assert experience_label(job("6 months of experience."),2)=="Stated minimum: 6 months"
    assert experience_evidence(job("No prior experience required."))["minimum_months"]==0
    assert experience_evidence(job("Up to 2 years of experience."))["minimum_months"]==0
    assert experience_label(job("Requires 3+ years of experience."),2) is None

def test_preferred_and_unrelated_years_are_not_hard_minimums():
    assert experience_evidence(job("3 years of experience preferred."))["kind"]=="unknown"
    assert experience_evidence(job("Our team has 10 years of experience."))["kind"]=="unknown"
    e=experience_evidence(job("Minimum 1 year of experience. 3 years of experience preferred."))
    assert e["minimum_months"]==12 and e["preferred"]
    assert experience_evidence(job("Python, RAG and SQL."))["kind"]=="unknown"
    assert experience_evidence(job("Python, RAG and SQL.", "Junior AI Engineer"))["kind"]=="early_signal"

def test_private_evidence_public_safe():
    j=job("Experience: 0–2 years. Python and RAG.")
    now=datetime.now(timezone.utc)
    row=shortlist([j],24,"ai_engineer","india",True,now,workspace=True)[0]
    assert row["experience_evidence"]["minimum_months"]==0
    assert "0–2 years" in row["experience_evidence"]["evidence"]
    assert "experience_evidence" not in shortlist([j],24,"ai_engineer","india",True,now)[0]

def test_linebreak_heading_and_yoe():
    assert experience_evidence(job("Experience:\n0–2 years"))["minimum_months"]==0
    assert experience_evidence(job("1+ YOE"))["minimum_months"]==12
