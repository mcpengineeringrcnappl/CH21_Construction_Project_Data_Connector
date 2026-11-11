"""Typed construction-data capabilities over source-labeled synthetic fixtures."""

from datetime import datetime, timezone

from pydantic import BaseModel, ConfigDict, ValidationError

from companion.policy import DomainError


class Contract(BaseModel):
    model_config = ConfigDict(extra="forbid")


class PurchaseOrder(Contract):
    reference: str
    state: str


class ConstructionData(Contract):
    project: str
    bim_object: str
    work_package: str
    purchase_order: PurchaseOrder
    safety_record: str


class CapabilityResult(Contract):
    source: str
    observed_at: str
    freshness_age_hours: float
    stale: bool
    limitation: str = "Synthetic construction fixtures only; no live BIM, schedule, procurement, or safety system is queried."


class BIMMetadataResult(CapabilityResult):
    allowed: bool = True
    summary: str
    project: str
    bim_object: str
    work_package: str | None


class ScheduleResourceResult(CapabilityResult):
    allowed: bool = True
    summary: str
    project: str
    work_package: str
    schedule_context: str


class ProcurementStatusResult(CapabilityResult):
    allowed: bool = True
    summary: str
    project: str
    purchase_order: PurchaseOrder


class SafetyDocumentResult(CapabilityResult):
    allowed: bool = True
    summary: str
    project: str
    document: str


FRESHNESS_BUDGET_HOURS = 24


def validated_data(record):
    try:
        return ConstructionData.model_validate(record["data"])
    except (KeyError, ValidationError) as error:
        raise DomainError("invalid_construction_context", "Construction context failed its typed contract.", 502) from error


def freshness(record):
    try:
        observed_at = datetime.fromisoformat(record["observed_at"].replace("Z", "+00:00"))
        if observed_at.tzinfo is None:
            raise ValueError("timezone required")
    except (KeyError, AttributeError, ValueError) as error:
        raise DomainError("invalid_source_timestamp", "Source freshness requires a timezone-aware server timestamp.", 502) from error
    age = max(0.0, (datetime.now(timezone.utc) - observed_at.astimezone(timezone.utc)).total_seconds() / 3600)
    return round(age, 3), age > FRESHNESS_BUDGET_HOURS


def common(record):
    age, stale = freshness(record)
    return {"source": record["source"], "observed_at": record["observed_at"],
            "freshness_age_hours": age, "stale": stale}


def bim_metadata_lookup(record, parameters):
    data = validated_data(record)
    include_work_package = parameters.get("include_work_package", True)
    return BIMMetadataResult(summary="Retrieved source-labeled BIM metadata for the authorized synthetic project.",
                             project=data.project, bim_object=data.bim_object,
                             work_package=data.work_package if include_work_package else None,
                             **common(record))


def schedule_resource(record, parameters):
    data = validated_data(record)
    return ScheduleResourceResult(summary="Retrieved bounded synthetic schedule context; no dates or critical path are inferred.",
                                   project=data.project, work_package=data.work_package,
                                   schedule_context="work-package-reference-only", **common(record))


def procurement_status(record, parameters):
    data = validated_data(record)
    return ProcurementStatusResult(summary="Retrieved the synthetic purchase-order state without submitting or modifying an order.",
                                   project=data.project, purchase_order=data.purchase_order,
                                   **common(record))


def safety_document_retrieval(record, parameters):
    data = validated_data(record)
    include_details = parameters.get("include_details", True)
    return SafetyDocumentResult(summary="Retrieved a source-labeled synthetic safety document reference; this is not a safety determination.",
                                project=data.project,
                                document=data.safety_record if include_details else "Synthetic safety document reference.",
                                **common(record))


CAPABILITIES = {
    "bim_metadata_lookup": (bim_metadata_lookup, BIMMetadataResult),
    "schedule_resource": (schedule_resource, ScheduleResourceResult),
    "procurement_status": (procurement_status, ProcurementStatusResult),
    "safety_document_retrieval": (safety_document_retrieval, SafetyDocumentResult),
}


def evaluate_capability(record, capability, parameters):
    if capability not in CAPABILITIES:
        raise DomainError("unknown_capability", "Unknown construction-data capability.", 404)
    handler, _ = CAPABILITIES[capability]
    output = handler(record, parameters)
    return {"allowed": output.allowed, "summary": output.summary,
            "facts": output.model_dump(mode="json"), "proposed_patch": {}}


def evaluate(record, parameters):
    return evaluate_capability(record, "bim_metadata_lookup", parameters)
