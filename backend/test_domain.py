"""Chapter 21 domain acceptance checks."""
import copy
from datetime import datetime, timedelta, timezone
import jsonschema
import pytest
from companion.config import PROFILE, domain
from companion.policy import DomainError


def record_fixture():
    return {**copy.deepcopy(PROFILE["records"][0]), "version": 1, "source": "sandbox://fixture", "observed_at": datetime.now(timezone.utc).isoformat()}


def test_capabilities_return_distinct_typed_construction_data():
    record = record_fixture()
    results = {}
    for descriptor in PROFILE["capabilities"]:
        handler, _ = domain.CAPABILITIES[descriptor["name"]]
        results[descriptor["name"]] = handler(record, descriptor["example_parameters"])
    assert results["bim_metadata_lookup"].bim_object == "BIM-ALPHA"
    assert results["schedule_resource"].schedule_context == "work-package-reference-only"
    assert results["procurement_status"].purchase_order.state == "pending"
    assert results["safety_document_retrieval"].document == "sandbox-only safety plan"
    assert len({type(result) for result in results.values()}) == len(PROFILE["capabilities"])


def test_freshness_uses_server_timestamp_not_request_parameters():
    recent = record_fixture()
    assert not domain.bim_metadata_lookup(recent, {"include_work_package": True}).stale
    stale = record_fixture()
    stale["observed_at"] = (datetime.now(timezone.utc) - timedelta(hours=48)).isoformat()
    assert domain.procurement_status(stale, {}).stale
    with pytest.raises(DomainError, match="timezone-aware"):
        domain.freshness({"observed_at": "2026-11-10T00:00:00", "source": "sandbox://fixture"})


def test_construction_detail_controls_are_bounded_and_strict():
    record = record_fixture()
    bim = domain.bim_metadata_lookup(record, {"include_work_package": False})
    safety = domain.safety_document_retrieval(record, {"include_details": False})
    assert bim.work_package is None
    assert safety.document == "Synthetic safety document reference."
    for descriptor in PROFILE["capabilities"]:
        jsonschema.validate(descriptor["example_parameters"], descriptor["parameter_schema"])
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate({"age_hours": 2}, descriptor["parameter_schema"])


def test_all_domain_entities_and_capabilities_are_declared():
    assert PROFILE["chapter"] == 21
    assert len(PROFILE["entities"]) >= 4
    assert len(PROFILE["capabilities"]) == 4
    jsonschema.validate(PROFILE["records"][0]["data"], PROFILE["record_schema"])
