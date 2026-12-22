
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class InvestigationCreate(BaseModel):
    title: str = Field(min_length=1, max_length=200)
    description: str | None = None


class InvestigationResponse(BaseModel):
    id: int
    title: str
    description: str | None
    status: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)

class EvidenceCreate(BaseModel):
    investigation_id: int = Field(gt=0)
    source_name: str = Field(min_length=1, max_length=200)
    source_url: str | None = Field(default=None, max_length=1000)
    evidence_type: str = Field(min_length=1, max_length=50)
    raw_content: str = Field(min_length=1)


class EvidenceResponse(BaseModel):
    id: int
    investigation_id: int
    source_name: str
    source_url: str | None
    evidence_type: str
    raw_content: str
    collected_at: datetime
    sha256_hash: str

    model_config = ConfigDict(from_attributes=True)

class EvidenceAnalysisCreate(BaseModel):
    evidence_id: int = Field(gt=0)
    analysis_type: str = Field(min_length=1, max_length=100)
    analysis_result: str = Field(min_length=1)


class EvidenceAnalysisResponse(BaseModel):
    id: int
    evidence_id: int
    analysis_type: str
    analysis_result: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)

from typing import Literal


class InboundTestMessage(BaseModel):
    investigation_id: int = Field(gt=0)

    platform: Literal[
        "test_messenger",
        "test_instagram",
        "test_whatsapp",
        "test_telegram",
        "test_x",
        "test_ecommerce",
    ]

    account_id: str = Field(min_length=1, max_length=200)
    conversation_id: str = Field(min_length=1, max_length=200)
    message_id: str = Field(min_length=1, max_length=200)

    message_text: str = Field(min_length=1, max_length=20000)
    received_at: datetime | None = None
    source_url: str | None = Field(default=None, max_length=1000)

    # This endpoint accepts authorized test messages only.
    authorized_test_event: bool = False
    participant_consent_confirmed: bool = False
