
import hashlib
import json
import os
import re
from datetime import datetime
from pathlib import Path

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from reportlab.lib.pagesizes import A4
from reportlab.platypus import (
    SimpleDocTemplate,
    Paragraph,
    Spacer,
    Preformatted,
)
from reportlab.lib.styles import getSampleStyleSheet

from database import Base, SessionLocal, engine
from models import AuditLog, Evidence, EvidenceAnalysis, Investigation
from schemas import (
    EvidenceAnalysisCreate,
    EvidenceAnalysisResponse,
    EvidenceCreate,
    EvidenceResponse,
    InvestigationCreate,
    InvestigationResponse,
)
from agents.extraction_agent import run_extraction
from agents.correlation_agent import run_correlation
from agents.reporting_agent import run_reporting
from agents.conversation_agent import run_conversation

from connectors.registry import (
    list_connectors,
    get_connector_summary,
)
from connectors.ecommerce_browser import (
    inspect_demo_site,
    inspect_demo_catalog,
)


# --------------------------------------------------
# DATABASE AND APPLICATION
# --------------------------------------------------

Base.metadata.create_all(bind=engine)

app = FastAPI(
    title="Multi-Agent OSINT System",
    description="Authorized Cyber Investigation Platform",
    version="1.9.0",
)


# --------------------------------------------------
# CORS CONFIGURATION
# --------------------------------------------------

# Read permitted frontend URLs from the environment.
# Multiple URLs can be separated by commas.
frontend_origins = [
    origin.strip().rstrip("/")
    for origin in os.getenv("FRONTEND_URLS", "").split(",")
    if origin.strip()
]

# Keep local development working.
frontend_origins.extend([
    "http://localhost:5173",
    "http://127.0.0.1:5173",
])

app.add_middleware(
    CORSMiddleware,
    allow_origins=list(set(frontend_origins)),
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# --------------------------------------------------
# REPORT STORAGE
# --------------------------------------------------

# Use a configurable directory for local or deployed storage.
# On Render, configure REPORTS_DIR=/var/data/reports
# if a persistent disk is mounted at /var/data.
DEFAULT_REPORTS_DIR = (
    Path(__file__).resolve().parent.parent / "reports"
)

REPORTS_DIR = Path(
    os.getenv("REPORTS_DIR", str(DEFAULT_REPORTS_DIR))
)

REPORTS_DIR.mkdir(parents=True, exist_ok=True)


# --------------------------------------------------
# REQUEST SCHEMAS
# --------------------------------------------------

class ConversationRequest(BaseModel):
    message: str


class InboundTestMessage(BaseModel):
    investigation_id: int = Field(gt=0)
    platform: str = Field(min_length=1, max_length=50)
    account_id: str = Field(min_length=1, max_length=200)
    conversation_id: str = Field(min_length=1, max_length=200)
    message_id: str = Field(min_length=1, max_length=200)
    message_text: str = Field(min_length=1, max_length=20000)
    received_at: datetime | None = None
    source_url: str | None = Field(default=None, max_length=1000)
    authorized_test_event: bool = False
    participant_consent_confirmed: bool = False


# --------------------------------------------------
# DATABASE SESSION AND AUDIT LOGGING
# --------------------------------------------------

def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def write_audit_log(
    db: Session,
    action: str,
    entity_type: str,
    entity_id: int | None = None,
    investigation_id: int | None = None,
    details: str | None = None,
):
    entry = AuditLog(
        investigation_id=investigation_id,
        action=action,
        entity_type=entity_type,
        entity_id=entity_id,
        details=details,
    )
    db.add(entry)
    db.commit()


# --------------------------------------------------
# HASHING
# --------------------------------------------------

def calculate_file_sha256(file_path: Path) -> str:
    """Calculate a file's SHA-256 hash in chunks."""
    sha256 = hashlib.sha256()

    with file_path.open("rb") as file:
        for chunk in iter(lambda: file.read(8192), b""):
            sha256.update(chunk)

    return sha256.hexdigest()


def calculate_text_sha256(content: str) -> str:
    """Calculate SHA-256 for the exact UTF-8 content."""
    return hashlib.sha256(content.encode("utf-8")).hexdigest()


# --------------------------------------------------
# MESSAGE EVIDENCE HELPERS
# --------------------------------------------------

def get_evidence_extraction_text(evidence: Evidence) -> str:
    """
    Return the actual message text for captured message events.
    Preserve the original raw_content in the database.
    """
    if evidence.evidence_type == "message_event":
        try:
            record = json.loads(evidence.raw_content)

            if isinstance(record, dict):
                message_text = record.get("message_text")

                if isinstance(message_text, str):
                    return message_text

        except (json.JSONDecodeError, TypeError):
            pass

    return evidence.raw_content


def get_extraction_data(evidence: Evidence) -> dict:
    """Run the extraction agent and return its structured result."""
    result = run_extraction(get_evidence_extraction_text(evidence))

    if not isinstance(result, dict):
        raise ValueError("Extraction agent returned an invalid result.")

    if "extracted_data" not in result:
        raise ValueError(
            "Extraction result does not contain extracted_data."
        )

    return result


# --------------------------------------------------
# HOME AND HEALTH
# --------------------------------------------------

@app.get("/")
def home():
    return {
        "project": "Multi-Agent OSINT System",
        "status": "Online",
        "message": "Backend is running successfully!",
    }


@app.get("/health")
def health():
    return {
        "status": "healthy",
        "backend": "active",
    }


# --------------------------------------------------
# CONNECTOR STATUS
# --------------------------------------------------

@app.get("/connectors/status")
def connector_status():
    """Return connector metadata and status counts."""
    return {
        "status": "success",
        "summary": get_connector_summary(),
        "connectors": list_connectors(),
    }


# --------------------------------------------------
# E-COMMERCE BROWSER CONNECTOR
# --------------------------------------------------

ALLOWED_ECOMMERCE_IDS = {
    "ecommerce_test_a",
    "ecommerce_test_b",
}


@app.post("/connectors/ecommerce/{site_id}/check")
async def check_ecommerce_connector(site_id: str):
    """
    Perform a read-only check against an approved demo site.
    """
    if site_id not in ALLOWED_ECOMMERCE_IDS:
        raise HTTPException(
            status_code=404,
            detail="Unknown or unauthorized demo connector.",
        )

    try:
        result = await inspect_demo_site(site_id)

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=f"Demo-site check failed: {type(exc).__name__}",
        ) from exc

    return {
        "status": (
            "success"
            if result.get("status") == "verified"
            else "failed"
        ),
        "result": result,
    }


# --------------------------------------------------
# E-COMMERCE PUBLIC CATALOG CONNECTOR
# --------------------------------------------------

@app.post("/connectors/ecommerce/{site_id}/catalog")
async def inspect_ecommerce_catalog(site_id: str):
    """
    Inspect publicly accessible catalog information.
    No authentication or CAPTCHA bypass, form submission,
    or purchases are performed.
    """
    if site_id not in ALLOWED_ECOMMERCE_IDS:
        raise HTTPException(
            status_code=404,
            detail="Unknown or unauthorized demo connector.",
        )

    try:
        result = await inspect_demo_catalog(site_id)

    except ValueError as exc:
        raise HTTPException(
            status_code=400,
            detail=str(exc),
        ) from exc

    except Exception as exc:
        raise HTTPException(
            status_code=502,
            detail=(
                "Demo catalog inspection failed: "
                f"{type(exc).__name__}"
            ),
        ) from exc

    return {
        "status": (
            "success"
            if result.get("status") == "verified"
            else result.get("status", "failed")
        ),
        "result": result,
    }


# --------------------------------------------------
# INVESTIGATION MANAGEMENT
# --------------------------------------------------

@app.post(
    "/investigations/",
    response_model=InvestigationResponse,
    status_code=201,
)
def create_investigation(
    investigation_data: InvestigationCreate,
    db: Session = Depends(get_db),
):
    title = investigation_data.title.strip()

    if not title:
        raise HTTPException(
            status_code=422,
            detail="Investigation title cannot be empty.",
        )

    investigation = Investigation(
        title=title,
        description=investigation_data.description,
    )

    db.add(investigation)
    db.commit()
    db.refresh(investigation)

    write_audit_log(
        db,
        "investigation_created",
        "investigation",
        entity_id=investigation.id,
        investigation_id=investigation.id,
        details=f"Created investigation: {investigation.title}",
    )

    return investigation


@app.get(
    "/investigations/",
    response_model=list[InvestigationResponse],
)
def list_investigations(db: Session = Depends(get_db)):
    return (
        db.query(Investigation)
        .order_by(Investigation.id.desc())
        .all()
    )


@app.get(
    "/investigations/{investigation_id}",
    response_model=InvestigationResponse,
)
def get_investigation(
    investigation_id: int,
    db: Session = Depends(get_db),
):
    investigation = db.get(Investigation, investigation_id)

    if investigation is None:
        raise HTTPException(404, "Investigation not found.")

    return investigation


@app.patch("/investigations/{investigation_id}/status")
def update_investigation_status(
    investigation_id: int,
    status: str,
    db: Session = Depends(get_db),
):
    allowed_statuses = {"open", "closed", "archived"}
    new_status = status.strip().lower()

    if new_status not in allowed_statuses:
        raise HTTPException(
            422,
            "Status must be open, closed, or archived.",
        )

    investigation = db.get(Investigation, investigation_id)

    if investigation is None:
        raise HTTPException(404, "Investigation not found.")

    old_status = investigation.status

    if old_status == new_status:
        return {
            "message": "Investigation already has this status.",
            "investigation_id": investigation.id,
            "old_status": old_status,
            "new_status": new_status,
        }

    investigation.status = new_status
    db.commit()
    db.refresh(investigation)

    write_audit_log(
        db,
        "investigation_status_updated",
        "investigation",
        entity_id=investigation.id,
        investigation_id=investigation.id,
        details=f"Status changed from {old_status} to {new_status}",
    )

    return {
        "message": "Investigation status updated successfully.",
        "investigation_id": investigation.id,
        "old_status": old_status,
        "new_status": investigation.status,
    }


# --------------------------------------------------
# EVIDENCE MANAGEMENT
# --------------------------------------------------

@app.post(
    "/investigations/{investigation_id}/evidence/",
    response_model=EvidenceResponse,
    status_code=201,
)
def create_evidence(
    investigation_id: int,
    evidence_data: EvidenceCreate,
    db: Session = Depends(get_db),
):
    if investigation_id != evidence_data.investigation_id:
        raise HTTPException(400, "Investigation IDs do not match.")

    investigation = db.get(Investigation, investigation_id)

    if investigation is None:
        raise HTTPException(404, "Investigation not found.")

    source_name = evidence_data.source_name.strip()
    evidence_type = evidence_data.evidence_type.strip()

    if not source_name or not evidence_type:
        raise HTTPException(
            422,
            "Source name and evidence type cannot be empty.",
        )

    raw_content = evidence_data.raw_content
    content_hash = calculate_text_sha256(raw_content)

    evidence = Evidence(
        investigation_id=investigation_id,
        source_name=source_name,
        source_url=evidence_data.source_url,
        evidence_type=evidence_type,
        raw_content=raw_content,
        sha256_hash=content_hash,
    )

    db.add(evidence)
    db.commit()
    db.refresh(evidence)

    write_audit_log(
        db,
        "evidence_created",
        "evidence",
        entity_id=evidence.id,
        investigation_id=investigation_id,
        details=(
            f"Evidence collected from {evidence.source_name}; "
            f"SHA-256: {evidence.sha256_hash}"
        ),
    )

    return evidence


@app.get(
    "/investigations/{investigation_id}/evidence/",
    response_model=list[EvidenceResponse],
)
def list_evidence(
    investigation_id: int,
    db: Session = Depends(get_db),
):
    if db.get(Investigation, investigation_id) is None:
        raise HTTPException(404, "Investigation not found.")

    return (
        db.query(Evidence)
        .filter(Evidence.investigation_id == investigation_id)
        .order_by(Evidence.id.asc())
        .all()
    )


@app.get("/evidence/{evidence_id}/verify")
def verify_evidence(
    evidence_id: int,
    db: Session = Depends(get_db),
):
    evidence = db.get(Evidence, evidence_id)

    if evidence is None:
        raise HTTPException(404, "Evidence not found.")

    calculated_hash = calculate_text_sha256(evidence.raw_content)
    integrity_valid = calculated_hash == evidence.sha256_hash

    write_audit_log(
        db,
        "evidence_integrity_checked",
        "evidence",
        entity_id=evidence.id,
        investigation_id=evidence.investigation_id,
        details=f"Integrity verification result: {integrity_valid}",
    )

    return {
        "evidence_id": evidence.id,
        "stored_hash": evidence.sha256_hash,
        "calculated_hash": calculated_hash,
        "integrity_valid": integrity_valid,
    }


# --------------------------------------------------
# AUTOMATIC AUTHORIZED TEST-MESSAGE CAPTURE
# --------------------------------------------------

ALLOWED_TEST_PLATFORMS = {
    "test_messenger",
    "test_instagram",
    "test_whatsapp",
    "test_telegram",
    "test_x",
    "test_ecommerce",
}


@app.post("/connectors/test/inbound-message", status_code=201)
def capture_inbound_test_message(
    event: InboundTestMessage,
    db: Session = Depends(get_db),
):
    """
    Capture an explicitly authorized test message as evidence.

    This is a local test-event ingestion endpoint, not a live
    social-media webhook or a real platform integration.
    """

    if event.platform not in ALLOWED_TEST_PLATFORMS:
        raise HTTPException(
            400,
            "Unsupported test platform.",
        )

    if not event.authorized_test_event:
        raise HTTPException(
            403,
            "Authorized test-event confirmation is required.",
        )

    if not event.participant_consent_confirmed:
        raise HTTPException(
            403,
            "Participant consent confirmation is required.",
        )

    investigation = db.get(Investigation, event.investigation_id)

    if investigation is None:
        raise HTTPException(404, "Investigation not found.")

    if investigation.status != "open":
        raise HTTPException(
            409,
            "Investigation must be open to capture evidence.",
        )

    message_text = event.message_text.strip()
    account_id = event.account_id.strip()
    conversation_id = event.conversation_id.strip()
    message_id = event.message_id.strip()

    if not all([
        message_text,
        account_id,
        conversation_id,
        message_id,
    ]):
        raise HTTPException(
            422,
            "Message text and identifiers cannot be empty.",
        )

    source_name = f"{event.platform} authorized test"

    # Detect duplicate events already stored in this investigation.
    existing_records = (
        db.query(Evidence)
        .filter(
            Evidence.investigation_id == event.investigation_id,
            Evidence.source_name == source_name,
            Evidence.evidence_type == "message_event",
        )
        .all()
    )

    for existing in existing_records:
        try:
            saved = json.loads(existing.raw_content)
        except (json.JSONDecodeError, TypeError):
            continue

        if (
            saved.get("account_id") == account_id
            and saved.get("conversation_id") == conversation_id
            and saved.get("message_id") == message_id
        ):
            return {
                "status": "already_captured",
                "simulation_only": True,
                "evidence_id": existing.id,
                "sha256_hash": existing.sha256_hash,
                "message": "This test message was already captured.",
            }

    received_at = (
        event.received_at.isoformat()
        if event.received_at
        else datetime.now().astimezone().isoformat()
    )

    message_record = {
        "record_type": "authorized_test_message",
        "simulation_only": True,
        "platform": event.platform,
        "account_id": account_id,
        "conversation_id": conversation_id,
        "message_id": message_id,
        "direction": "incoming",
        "received_at": received_at,
        "message_text": message_text,
    }

    raw_content = json.dumps(
        message_record,
        ensure_ascii=False,
        sort_keys=True,
    )

    content_hash = calculate_text_sha256(raw_content)

    evidence = Evidence(
        investigation_id=event.investigation_id,
        source_name=source_name,
        source_url=event.source_url,
        evidence_type="message_event",
        raw_content=raw_content,
        sha256_hash=content_hash,
    )

    extraction_status = "completed"

    try:
        db.add(evidence)
        db.flush()

        # Extract from message text, not JSON metadata.
        try:
            extraction_result = run_extraction(message_text)

            analysis_result = {
                "source_evidence_id": evidence.id,
                "platform": event.platform,
                "account_id": account_id,
                "conversation_id": conversation_id,
                "message_id": message_id,
                "extraction": extraction_result,
                "verification_status": "unverified",
                "simulation_only": True,
            }

            db.add(EvidenceAnalysis(
                evidence_id=evidence.id,
                analysis_type="automatic_message_extraction",
                analysis_result=json.dumps(
                    analysis_result,
                    ensure_ascii=False,
                ),
            ))

        except Exception as exc:
            # Preserve the original evidence if extraction fails.
            extraction_status = "failed"

            db.add(EvidenceAnalysis(
                evidence_id=evidence.id,
                analysis_type="automatic_message_extraction_error",
                analysis_result=json.dumps({
                    "source_evidence_id": evidence.id,
                    "status": "failed",
                    "error_type": type(exc).__name__,
                    "message": (
                        "Original evidence was preserved. "
                        "Extraction requires review."
                    ),
                }),
            ))

        db.add(AuditLog(
            investigation_id=event.investigation_id,
            action="authorized_test_message_captured",
            entity_type="evidence",
            entity_id=evidence.id,
            details=json.dumps({
                "platform": event.platform,
                "account_id": account_id,
                "conversation_id": conversation_id,
                "message_id": message_id,
                "sha256_hash": content_hash,
                "extraction_status": extraction_status,
                "simulation_only": True,
            }),
        ))

        db.commit()
        db.refresh(evidence)

    except Exception as exc:
        db.rollback()

        raise HTTPException(
            status_code=500,
            detail=(
                "Failed to save test-message evidence: "
                f"{type(exc).__name__}"
            ),
        ) from exc

    return {
        "status": "captured",
        "simulation_only": True,
        "investigation_id": evidence.investigation_id,
        "evidence_id": evidence.id,
        "source_name": evidence.source_name,
        "evidence_type": evidence.evidence_type,
        "sha256_hash": evidence.sha256_hash,
        "extraction_status": extraction_status,
        "message": "Test message captured as evidence.",
    }


# --------------------------------------------------
# EVIDENCE ANALYSIS
# --------------------------------------------------

@app.post(
    "/evidence/{evidence_id}/analysis/",
    response_model=EvidenceAnalysisResponse,
    status_code=201,
)
def create_evidence_analysis(
    evidence_id: int,
    analysis_data: EvidenceAnalysisCreate,
    db: Session = Depends(get_db),
):
    if evidence_id != analysis_data.evidence_id:
        raise HTTPException(400, "Evidence IDs do not match.")

    evidence = db.get(Evidence, evidence_id)

    if evidence is None:
        raise HTTPException(404, "Evidence not found.")

    analysis_type = analysis_data.analysis_type.strip()
    analysis_result = analysis_data.analysis_result.strip()

    if not analysis_type or not analysis_result:
        raise HTTPException(
            422,
            "Analysis type and result cannot be empty.",
        )

    analysis = EvidenceAnalysis(
        evidence_id=evidence_id,
        analysis_type=analysis_type,
        analysis_result=analysis_result,
    )

    db.add(analysis)
    db.commit()
    db.refresh(analysis)

    write_audit_log(
        db,
        "evidence_analysis_created",
        "evidence_analysis",
        entity_id=analysis.id,
        investigation_id=evidence.investigation_id,
        details=(
            f"Analysis type: {analysis.analysis_type}; "
            f"Evidence ID: {evidence_id}"
        ),
    )

    return analysis


@app.get("/evidence/{evidence_id}/analysis/")
def list_evidence_analysis(
    evidence_id: int,
    db: Session = Depends(get_db),
):
    if db.get(Evidence, evidence_id) is None:
        raise HTTPException(404, "Evidence not found.")

    return (
        db.query(EvidenceAnalysis)
        .filter(EvidenceAnalysis.evidence_id == evidence_id)
        .order_by(EvidenceAnalysis.id.asc())
        .all()
    )


# --------------------------------------------------
# AUDIT LOGS
# --------------------------------------------------

@app.get("/audit-logs/")
def list_audit_logs(db: Session = Depends(get_db)):
    logs = (
        db.query(AuditLog)
        .order_by(AuditLog.id.desc())
        .all()
    )

    return [
        {
            "id": log.id,
            "investigation_id": log.investigation_id,
            "action": log.action,
            "entity_type": log.entity_type,
            "entity_id": log.entity_id,
            "details": log.details,
            "created_at": log.created_at,
        }
        for log in logs
    ]


# --------------------------------------------------
# INFORMATION EXTRACTION AGENT
# --------------------------------------------------

@app.post("/evidence/{evidence_id}/extract")
def extract_evidence_information(
    evidence_id: int,
    db: Session = Depends(get_db),
):
    evidence = db.get(Evidence, evidence_id)

    if evidence is None:
        raise HTTPException(404, "Evidence not found.")

    result = get_extraction_data(evidence)

    write_audit_log(
        db,
        "evidence_information_extracted",
        "evidence",
        entity_id=evidence.id,
        investigation_id=evidence.investigation_id,
        details="Information extraction completed.",
    )

    return {
        "evidence_id": evidence.id,
        "source_name": evidence.source_name,
        "extraction": result,
    }


# --------------------------------------------------
# INTELLIGENCE CORRELATION AGENT
# --------------------------------------------------

@app.post("/investigations/{investigation_id}/correlate")
def correlate_investigation_evidence(
    investigation_id: int,
    db: Session = Depends(get_db),
):
    investigation = db.get(Investigation, investigation_id)

    if investigation is None:
        raise HTTPException(404, "Investigation not found.")

    evidence_list = (
        db.query(Evidence)
        .filter(Evidence.investigation_id == investigation_id)
        .order_by(Evidence.id.asc())
        .all()
    )

    if not evidence_list:
        raise HTTPException(
            400,
            "This investigation has no evidence to correlate.",
        )

    evidence_records = []

    for evidence in evidence_list:
        extraction = get_extraction_data(evidence)

        evidence_records.append({
            "evidence_id": evidence.id,
            "extracted_data": extraction["extracted_data"],
        })

    result = run_correlation(evidence_records)
    correlations = result["correlations"]
    saved_analysis_ids = []

    for evidence in evidence_list:
        relevant_correlations = [
            item
            for item in correlations
            if evidence.id in item["evidence_ids"]
        ]

        analysis = EvidenceAnalysis(
            evidence_id=evidence.id,
            analysis_type="intelligence_correlation",
            analysis_result=json.dumps(
                {
                    "investigation_id": investigation_id,
                    "correlations": relevant_correlations,
                },
                ensure_ascii=False,
            ),
        )

        db.add(analysis)
        db.flush()
        saved_analysis_ids.append(analysis.id)

    db.commit()

    write_audit_log(
        db,
        "intelligence_correlation_completed",
        "investigation",
        entity_id=investigation_id,
        investigation_id=investigation_id,
        details=(
            f"Correlated {len(evidence_list)} evidence records; "
            f"found {len(correlations)} shared indicators."
        ),
    )

    return {
        "investigation_id": investigation_id,
        "investigation_title": investigation.title,
        "status": result["status"],
        "evidence_count": len(evidence_list),
        "correlation_count": len(correlations),
        "correlations": correlations,
        "saved_analysis_ids": saved_analysis_ids,
        "note": (
            "Shared indicators are leads for review, not proof "
            "of a shared identity or wrongdoing."
        ),
    }


# --------------------------------------------------
# REPORTING AGENT
# --------------------------------------------------

@app.post("/investigations/{investigation_id}/report")
def generate_investigation_report(
    investigation_id: int,
    db: Session = Depends(get_db),
):
    investigation = db.get(Investigation, investigation_id)

    if investigation is None:
        raise HTTPException(404, "Investigation not found.")

    evidence_items = (
        db.query(Evidence)
        .filter(Evidence.investigation_id == investigation_id)
        .order_by(Evidence.id.asc())
        .all()
    )

    if not evidence_items:
        raise HTTPException(
            400,
            "No evidence found for this investigation.",
        )

    evidence_records = []

    for item in evidence_items:
        extraction = get_extraction_data(item)

        evidence_records.append({
            "evidence_id": item.id,
            "source_name": item.source_name,
            "source_url": item.source_url,
            "evidence_type": item.evidence_type,
            "extracted_data": extraction["extracted_data"],
        })

    correlation_result = run_correlation(evidence_records)

    investigation_data = {
        "id": investigation.id,
        "title": investigation.title,
        "description": investigation.description,
        "status": investigation.status,
    }

    reporting_result = run_reporting(
        investigation=investigation_data,
        evidence_records=evidence_records,
        correlations=correlation_result["correlations"],
    )

    db.add(AuditLog(
        investigation_id=investigation_id,
        action="investigation_report_generated",
        entity_type="investigation",
        entity_id=investigation_id,
        details=(
            f"Report generated for {len(evidence_records)} evidence "
            f"records with {len(correlation_result['correlations'])} "
            "shared indicators."
        ),
    ))
    db.commit()

    return {
        "investigation_id": investigation_id,
        "status": reporting_result["status"],
        "report": reporting_result["report"],
        "json_report": reporting_result["json_report"],
    }


# --------------------------------------------------
# CONVERSATION MANAGEMENT AGENT
# --------------------------------------------------

@app.post("/conversation/")
def conversation_endpoint(
    request: ConversationRequest,
    db: Session = Depends(get_db),
):
    message = request.message.strip()

    if not message:
        raise HTTPException(400, "Message cannot be empty.")

    result = run_conversation(message)
    intent = result["intent"]

    if intent == "extract_information":
        match = re.search(
            r"\bevidence\s*(?:id)?\s*#?\s*(\d+)\b",
            message,
            re.IGNORECASE,
        )

        if match is None:
            return {
                "user_message": message,
                "status": "needs_input",
                "intent": intent,
                "response": (
                    "Please include the evidence ID. "
                    "Example: Extract email addresses and IP "
                    "addresses from evidence 5."
                ),
            }

        evidence_id = int(match.group(1))
        evidence = db.get(Evidence, evidence_id)

        if evidence is None:
            raise HTTPException(
                404,
                f"Evidence ID {evidence_id} was not found.",
            )

        extraction_result = get_extraction_data(evidence)

        analysis = EvidenceAnalysis(
            evidence_id=evidence.id,
            analysis_type="information_extraction",
            analysis_result=json.dumps(
                extraction_result,
                ensure_ascii=False,
            ),
        )

        db.add(analysis)
        db.commit()
        db.refresh(analysis)

        write_audit_log(
            db,
            "conversation_extraction_completed",
            "evidence",
            entity_id=evidence.id,
            investigation_id=evidence.investigation_id,
            details=(
                "Information extraction executed through conversation; "
                f"analysis ID: {analysis.id}"
            ),
        )

        return {
            "user_message": message,
            "status": "completed",
            "intent": intent,
            "evidence_id": evidence.id,
            "source_name": evidence.source_name,
            "analysis_id": analysis.id,
            "response": "Information extraction completed successfully.",
            "extraction": extraction_result,
            "note": (
                "Extracted indicators are pattern-based matches, "
                "not verified identities or proof of wrongdoing."
            ),
        }

    if intent == "correlate_evidence":
        match = re.search(
            r"\binvestigation\s*(?:id)?\s*#?\s*(\d+)\b",
            message,
            re.IGNORECASE,
        )

        if match is None:
            return {
                "user_message": message,
                "status": "needs_input",
                "intent": intent,
                "response": (
                    "Please include the investigation ID. "
                    "Example: Correlate evidence for investigation 5."
                ),
            }

        investigation_id = int(match.group(1))

        correlation_result = correlate_investigation_evidence(
            investigation_id=investigation_id,
            db=db,
        )

        return {
            "user_message": message,
            "status": correlation_result["status"],
            "intent": intent,
            "investigation_id": investigation_id,
            "response": "Evidence correlation completed successfully.",
            "correlation": correlation_result,
        }

    if intent == "generate_report":
        match = re.search(
            r"\binvestigation\s*(?:id)?\s*#?\s*(\d+)\b",
            message,
            re.IGNORECASE,
        )

        if match is None:
            return {
                "user_message": message,
                "status": "needs_input",
                "intent": intent,
                "response": (
                    "Please include the investigation ID. "
                    "Example: Generate a report for investigation 5."
                ),
            }

        investigation_id = int(match.group(1))

        report_result = generate_investigation_report(
            investigation_id=investigation_id,
            db=db,
        )

        return {
            "user_message": message,
            "status": report_result["status"],
            "intent": intent,
            "investigation_id": investigation_id,
            "response": "Investigation report generated successfully.",
            "report": report_result["report"],
            "json_report": report_result["json_report"],
        }

    return {
        "user_message": message,
        "status": result["status"],
        "intent": intent,
        "response": result["response"],
        "note": (
            "Automatic execution is currently enabled for "
            "information extraction, intelligence correlation, "
            "and report generation only."
        ),
    }


# --------------------------------------------------
# REPORT EXPORT: JSON, PDF, AND MANIFEST
# --------------------------------------------------

@app.post("/investigations/{investigation_id}/export")
def export_investigation_report(
    investigation_id: int,
    format: str = "both",
    db: Session = Depends(get_db),
):
    export_format = format.strip().lower()

    if export_format not in ("json", "pdf", "both"):
        raise HTTPException(
            400,
            "Format must be json, pdf, or both.",
        )

    result = generate_investigation_report(
        investigation_id=investigation_id,
        db=db,
    )

    report_data = result["report"]
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    base_name = f"investigation_{investigation_id}_{timestamp}"

    created_files = []
    manifest_files = []

    if export_format in ("json", "both"):
        json_path = REPORTS_DIR / f"{base_name}.json"

        json_path.write_text(
            json.dumps(
                report_data,
                indent=2,
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )

        created_files.append({
            "filename": json_path.name,
            "download_url": f"/reports/{json_path.name}",
        })

        manifest_files.append({
            "filename": json_path.name,
            "format": "json",
            "size_bytes": json_path.stat().st_size,
            "sha256": calculate_file_sha256(json_path),
        })

    if export_format in ("pdf", "both"):
        pdf_path = REPORTS_DIR / f"{base_name}.pdf"
        styles = getSampleStyleSheet()

        pdf = SimpleDocTemplate(
            str(pdf_path),
            pagesize=A4,
            title=f"Investigation Report {investigation_id}",
        )

        report_json = json.dumps(
            report_data,
            indent=2,
            ensure_ascii=True,
        )

        story = [
            Paragraph("Investigation Report", styles["Title"]),
            Spacer(1, 12),
            Paragraph(
                f"Investigation ID: {investigation_id}",
                styles["Normal"],
            ),
            Spacer(1, 12),
            Paragraph("Report Data", styles["Heading2"]),
            Spacer(1, 8),
            Preformatted(
                report_json,
                styles["Code"],
                maxLineLength=85,
            ),
        ]

        pdf.build(story)

        created_files.append({
            "filename": pdf_path.name,
            "download_url": f"/reports/{pdf_path.name}",
        })

        manifest_files.append({
            "filename": pdf_path.name,
            "format": "pdf",
            "size_bytes": pdf_path.stat().st_size,
            "sha256": calculate_file_sha256(pdf_path),
        })

    manifest = {
        "manifest_version": "1.0",
        "investigation_id": investigation_id,
        "export_timestamp": datetime.now().astimezone().isoformat(),
        "export_format": export_format,
        "hash_algorithm": "SHA-256",
        "files": manifest_files,
        "integrity_note": (
            "Hashes help detect changes to exported files after "
            "manifest creation. They do not independently prove "
            "the authenticity of the original evidence."
        ),
    }

    manifest_path = REPORTS_DIR / f"{base_name}.manifest.json"

    manifest_path.write_text(
        json.dumps(
            manifest,
            indent=2,
            ensure_ascii=False,
        ),
        encoding="utf-8",
    )

    created_files.append({
        "filename": manifest_path.name,
        "download_url": f"/reports/{manifest_path.name}",
    })

    write_audit_log(
        db,
        "investigation_report_exported",
        "investigation",
        entity_id=investigation_id,
        investigation_id=investigation_id,
        details=(
            f"Report exported in {export_format} format. Files: "
            f"{', '.join(item['filename'] for item in created_files)}"
        ),
    )

    return {
        "status": "completed",
        "investigation_id": investigation_id,
        "format": export_format,
        "files": created_files,
        "manifest": manifest,
        "message": (
            "Report export and SHA-256 manifest creation "
            "completed successfully."
        ),
    }


# --------------------------------------------------
# REPORT INTEGRITY VERIFICATION WITH AUDIT LOGGING
# --------------------------------------------------

@app.get("/reports/verify/{filename}")
def verify_exported_report(
    filename: str,
    db: Session = Depends(get_db),
):
    def log_verification(
        action: str,
        details: dict,
        investigation_id: int | None = None,
    ):
        write_audit_log(
            db=db,
            action=action,
            entity_type="exported_report",
            entity_id=investigation_id,
            investigation_id=investigation_id,
            details=json.dumps(details, ensure_ascii=False),
        )

    if (
        not filename
        or Path(filename).name != filename
        or not filename.endswith((".json", ".pdf"))
    ):
        log_verification(
            action="exported_report_verification_failed",
            details={
                "filename": filename,
                "reason": "Invalid report filename.",
            },
        )
        raise HTTPException(400, "Invalid report filename.")

    file_path = REPORTS_DIR / filename

    if not file_path.is_file():
        log_verification(
            action="exported_report_verification_failed",
            details={
                "filename": filename,
                "reason": "Report file not found.",
            },
        )
        raise HTTPException(404, "Report file not found.")

    for manifest_path in REPORTS_DIR.glob(
        "investigation_*.manifest.json"
    ):
        try:
            manifest_data = json.loads(
                manifest_path.read_text(encoding="utf-8")
            )
        except (OSError, json.JSONDecodeError):
            continue

        for manifest_file in manifest_data.get("files", []):
            if manifest_file.get("filename") != filename:
                continue

            investigation_id = manifest_data.get("investigation_id")

            if not isinstance(investigation_id, int):
                investigation_id = None

            stored_hash = manifest_file.get("sha256")

            if not stored_hash:
                log_verification(
                    action="exported_report_verification_failed",
                    investigation_id=investigation_id,
                    details={
                        "filename": filename,
                        "manifest_filename": manifest_path.name,
                        "reason": "Manifest has no SHA-256 hash.",
                    },
                )

                raise HTTPException(
                    422,
                    "Manifest does not contain a SHA-256 hash.",
                )

            calculated_hash = calculate_file_sha256(file_path)
            integrity_valid = calculated_hash == stored_hash
            status = "verified" if integrity_valid else "mismatch"

            log_verification(
                action="exported_report_verification_completed",
                investigation_id=investigation_id,
                details={
                    "filename": filename,
                    "manifest_filename": manifest_path.name,
                    "status": status,
                    "integrity_valid": integrity_valid,
                    "hash_algorithm": "SHA-256",
                    "stored_sha256": stored_hash,
                    "calculated_sha256": calculated_hash,
                },
            )

            return {
                "status": status,
                "investigation_id": investigation_id,
                "filename": filename,
                "manifest_filename": manifest_path.name,
                "hash_algorithm": "SHA-256",
                "stored_sha256": stored_hash,
                "calculated_sha256": calculated_hash,
                "integrity_valid": integrity_valid,
                "message": (
                    "File matches the hash recorded in the manifest."
                    if integrity_valid
                    else (
                        "File differs from the hash recorded "
                        "in the manifest."
                    )
                ),
            }

    log_verification(
        action="exported_report_verification_failed",
        details={
            "filename": filename,
            "reason": "No export manifest found for this file.",
        },
    )

    raise HTTPException(
        404,
        "No export manifest found for this file.",
    )


# --------------------------------------------------
# REPORT DOWNLOAD
# --------------------------------------------------

@app.get("/reports/{filename}")
def download_report(filename: str):
    if (
        not filename
        or Path(filename).name != filename
        or not filename.endswith((".json", ".pdf"))
    ):
        raise HTTPException(400, "Invalid report filename.")

    file_path = REPORTS_DIR / filename

    if not file_path.is_file():
        raise HTTPException(404, "Report file not found.")

    return FileResponse(
        path=file_path,
        filename=filename,
    )
