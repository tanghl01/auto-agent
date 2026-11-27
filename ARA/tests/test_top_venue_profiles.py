import json

from ara.top_venue_profiles import (
    build_top_venue_profile_catalog,
    export_top_venue_profiles,
    get_domain_profile,
    get_venue_profile,
    validate_top_venue_profile_catalog,
)


def test_builtin_top_venue_catalog_is_valid_and_cross_domain():
    catalog = build_top_venue_profile_catalog()
    validation = validate_top_venue_profile_catalog(catalog)

    assert catalog["schema_version"] == "ara.top_venue.profile_catalog.v1"
    assert catalog["control_layer"] == "ara"
    assert catalog["private_manuscript_imports"] is False
    assert catalog["domain_lab_internals_imported"] is False
    assert validation.valid is True
    assert validation.errors == []
    assert validation.counts["domains"] >= 7
    assert validation.counts["venues"] >= 4
    assert validation.counts["contribution_types"] >= 10
    assert any(item["contribution_type"] == "systems" for item in catalog["contribution_types"])
    assert any(venue["venue_id"] == "top_systems_conference" for venue in catalog["venues"])


def test_domain_and_venue_profiles_capture_top_tier_requirements():
    ai_profile = get_domain_profile("ai_ml")
    generic_venue = get_venue_profile("generic_top_tier")

    assert ai_profile.schema_version == "ara.top_venue.domain_profile.v1"
    assert ai_profile.handoff_lab == "aira"
    assert "benchmark" in ai_profile.evidence_types
    assert "main_claim_requires" in ai_profile.claim_strength_rules
    assert "systems" in get_domain_profile("computer_systems").preferred_contribution_types
    assert generic_venue.schema_version == "ara.top_venue.venue_profile.v1"
    assert generic_venue.contribution_thresholds["main_contribution"] == "sufficient"
    assert "missing_submission_required_forms" in generic_venue.reject_risks
    assert "reproducibility_or_data_availability_statement" in generic_venue.required_submission_items


def test_catalog_validation_rejects_broken_references():
    catalog = build_top_venue_profile_catalog()
    catalog["venues"][0] = dict(catalog["venues"][0])
    catalog["venues"][0]["reject_risks"] = ["not_a_real_risk"]

    validation = validate_top_venue_profile_catalog(catalog)

    assert validation.valid is False
    assert any("not_a_real_risk" in error for error in validation.errors)


def test_export_top_venue_profiles_writes_public_handoff_seed_files(tmp_path):
    result = export_top_venue_profiles(tmp_path, domain_id="blockchain_security", venue_id="top_security_conference")

    assert result["schema_version"] == "ara.top_venue.profile_export.v1"
    assert result["private_manuscript_imports"] is False
    assert set(result["output_files"]) == {
        "domain_profile.json",
        "venue_profile.json",
        "contribution_types.json",
        "desk_reject_risks.json",
        "required_submission_items.json",
    }

    domain = json.loads((tmp_path / "domain_profile.json").read_text(encoding="utf-8"))
    venue = json.loads((tmp_path / "venue_profile.json").read_text(encoding="utf-8"))
    required_items = json.loads((tmp_path / "required_submission_items.json").read_text(encoding="utf-8"))

    assert domain["domain_id"] == "blockchain_security"
    assert domain["handoff_lab"] == "abra"
    assert venue["venue_id"] == "top_security_conference"
    assert "responsible_disclosure_statement" in venue["required_submission_items"]
    assert any(
        item["item_id"] == "responsible_disclosure_statement"
        for item in required_items["required_submission_items"]
    )
