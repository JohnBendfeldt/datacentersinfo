"""Unit tests for geographic normalization, Haversine math, and spatial deduplication."""

from atlas_pipeline.normalize import (
    RawFacility,
    deduplicate_facilities,
    haversine_miles,
    is_valid_us_coord,
    normalize_operator,
    normalize_state,
)


def test_normalize_state():
    assert normalize_state("Virginia") == "VA"
    assert normalize_state("tx") == "TX"
    assert normalize_state("Washington, D.C.") == "DC"
    assert normalize_state("Ashburn, VA") == "VA"
    assert normalize_state("Germany") is None


def test_valid_us_coords():
    assert is_valid_us_coord(39.016, -77.459) is True   # Ashburn, VA
    assert is_valid_us_coord(61.218, -149.900) is True  # Anchorage, AK
    assert is_valid_us_coord(21.307, -157.858) is True  # Honolulu, HI
    assert is_valid_us_coord(51.507, -0.127) is False   # London, UK
    assert is_valid_us_coord(None, -77.0) is False


def test_haversine_distance():
    # Ashburn, VA to Washington, DC is ~27 miles
    d = haversine_miles(39.0438, -77.4874, 38.9072, -77.0369)
    assert 24.0 < d < 30.0
    assert haversine_miles(39.0, -77.0, 39.0, -77.0) == 0.0


def test_operator_normalization():
    assert normalize_operator("Amazon Web Services (AWS)") == "Amazon / AWS"
    assert normalize_operator("Equinix, Inc.") == "Equinix"
    assert normalize_operator("Unknown") is None


def test_spatial_deduplication_merges_multi_source_site():
    raw = [
        RawFacility(
            source="peeringdb",
            source_id="pdb-1",
            name="Equinix DC11 Ashburn",
            operator="Equinix, Inc.",
            state="VA",
            city="Ashburn",
            address="21715 Filigree Ct",
            lat=39.01636,
            lng=-77.45902,
            priority=82,
        ),
        RawFacility(
            source="im3_atlas",
            source_id="im3-99",
            name="Equinix DC11",
            operator="Equinix",
            state="VA",
            county="Loudoun County",
            sqft=340000.0,
            lat=39.01650,
            lng=-77.45890,
            priority=72,
        ),
        RawFacility(
            source="atlas_map",
            source_id="atlas-500",
            name="Digital Realty Dallas",
            operator="Digital Realty",
            state="TX",
            city="Dallas",
            lat=32.7850,
            lng=-96.8010,
            priority=62,
        ),
    ]
    merged = deduplicate_facilities(raw)
    assert len(merged) == 2
    ashburn = next(f for f in merged if f.state == "VA")
    assert len(ashburn.sources) == 2
    assert ashburn.county == "Loudoun County"
    assert ashburn.address == "21715 Filigree Ct"
    assert ashburn.sqft == 340000.0


def test_state_coord_consistency_rejects_mismatched_geocode():
    raw = [
        RawFacility(
            source="atlas_map",
            source_id="bad-1",
            name="Raleigh Bad Geocode",
            operator="TestCo",
            state="NC",
            lat=25.7617,  # Miami, FL coordinates wrongly tagged NC
            lng=-80.1918,
            priority=60,
        ),
        RawFacility(
            source="atlas_map",
            source_id="good-1",
            name="Raleigh Good Geocode",
            operator="TestCo",
            state="NC",
            lat=35.7796,
            lng=-78.6382,
            priority=60,
        ),
    ]
    merged = deduplicate_facilities(raw)
    assert len(merged) == 1
    assert merged[0].name == "Raleigh Good Geocode"


def test_zip_state_disambiguation_ashburn_va():
    raw = [
        RawFacility(
            source="atlas_map",
            source_id="ash-1",
            name="21551 Beaumeade Cir",
            operator="Digital Realty",
            state="DC",  # Mistagged upstream as DC
            address="21551 Beaumeade Cir 20147 Ashburn United States",
            lat=39.016,
            lng=-77.459,
            priority=60,
        ),
    ]
    merged = deduplicate_facilities(raw)
    assert len(merged) == 1
    assert merged[0].state == "VA"


def test_global_deduplication_and_null_island_rejection():
    raw = [
        RawFacility(
            source="peeringdb",
            source_id="pdb-ld5",
            name="Equinix LD5 Slough",
            operator="Equinix",
            country="GB",
            state="Berkshire",
            city="Slough",
            lat=51.5225,
            lng=-0.6295,
            priority=82,
        ),
        RawFacility(
            source="atlas_map",
            source_id="atlas-ld5",
            name="Equinix LD5",
            operator="Equinix, Inc.",
            country="United Kingdom",
            state="England",
            city="Slough",
            lat=51.5226,
            lng=-0.6294,
            priority=62,
        ),
        RawFacility(
            source="peeringdb",
            source_id="pdb-ty2",
            name="Equinix TY2 Tokyo",
            operator="Equinix",
            country="JP",
            state="Tokyo",
            city="Tokyo",
            lat=35.6261,
            lng=139.7495,
            priority=82,
        ),
        RawFacility(
            source="atlas_map",
            source_id="null-island",
            name="Broken Null Island",
            operator="BadGeo",
            country="DE",
            state="",
            lat=0.0,
            lng=0.0,
            priority=62,
        ),
    ]
    merged = deduplicate_facilities(raw)
    assert len(merged) == 2
    gb = next(f for f in merged if f.country == "GB")
    jp = next(f for f in merged if f.country == "JP")
    assert gb.country_name == "United Kingdom"
    assert gb.region == "Europe"
    assert len(gb.sources) == 2
    assert jp.country_name == "Japan"
    assert jp.region == "Asia-Pacific"


def test_country_bounds_rejects_wrong_continent_geocodes():
    raw = [
        RawFacility(
            source="atlas_map",
            source_id="bad-gb-phx",
            name="UK Misplaced in Phoenix",
            operator="TestCo",
            country="GB",
            state="",
            lat=33.45,
            lng=-112.07,
            priority=62,
        ),
        RawFacility(
            source="atlas_map",
            source_id="bad-mx-it",
            name="Mexico Misplaced in Italy",
            operator="TestCo",
            country="MX",
            state="",
            lat=40.85,
            lng=14.27,
            priority=62,
        ),
        RawFacility(
            source="atlas_map",
            source_id="bad-co-ca",
            name="Colombia Misplaced in British Columbia",
            operator="TestCo",
            country="CO",
            state="",
            lat=56.97,
            lng=-122.10,
            priority=62,
        ),
        RawFacility(
            source="atlas_map",
            source_id="good-fr-reunion",
            name="Reunion Subsea Hub",
            operator="Orange",
            country="FR",
            state="La Réunion",
            lat=-20.88,
            lng=55.45,
            priority=62,
        ),
        RawFacility(
            source="peeringdb",
            source_id="good-mx-qro",
            name="Equinix MX2 Queretaro",
            operator="Equinix",
            country="MX",
            state="Querétaro",
            lat=20.59,
            lng=-100.39,
            priority=82,
        ),
    ]
    merged = deduplicate_facilities(raw)
    assert len(merged) == 2
    assert {f.country for f in merged} == {"FR", "MX"}


def test_landmark_dedup_preserves_curated_status_and_specs():
    raw = [
        RawFacility(
            source="landmark",
            source_id="landmark-project-blue-tucson-az",
            name="Project Blue Tucson Campus",
            operator="Beale Infrastructure / Amazon",
            country="US",
            state="AZ",
            city="Tucson",
            lat=32.0928,
            lng=-110.7712,
            status="under_construction",
            power_mw=286.0,
            investment_million_usd=3600.0,
            priority=100,
        ),
        RawFacility(
            source="atlas_map",
            source_id="atlas-pb",
            name="Project Blue Data Center",
            operator="Beale Infrastructure",
            country="US",
            state="AZ",
            city="Tucson",
            lat=32.1180,  # ~1.9 miles away
            lng=-110.7800,
            status="operating",
            power_mw=600.0,
            priority=62,
        ),
        RawFacility(
            source="im3_atlas",
            source_id="im3-unrelated",
            name="DirecTV Tucson Facility",
            operator="DirecTV",
            country="US",
            state="AZ",
            city="Tucson",
            lat=32.1020,  # ~0.9 miles away, unrelated operator/name
            lng=-110.7750,
            status="operating",
            priority=72,
        ),
    ]
    merged = deduplicate_facilities(raw)
    assert len(merged) == 2
    pb = next(f for f in merged if f.id == "landmark-project-blue-tucson-az")
    assert pb.status == "under_construction"
    assert pb.power_mw == 286.0
    assert len(pb.sources) == 2




