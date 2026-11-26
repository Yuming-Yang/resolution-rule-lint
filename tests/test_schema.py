from rrlint.schema import NOT_STATED, RESOLUTION_FIELDS, Field, RuleSpec, Span


def test_every_resolution_field_is_an_attribute():
    spec = RuleSpec()
    for name in RESOLUTION_FIELDS:
        assert spec.get(name) is None


def test_not_stated_is_distinct_from_missing():
    spec = RuleSpec(timezone=Field(NOT_STATED, Span(0, 5), "tz.none"))
    assert spec.timezone is not None and not spec.timezone.stated
    assert spec.revisions is None
    assert spec.to_dict() == {
        "timezone": {"value": NOT_STATED, "span": {"start": 0, "end": 5}, "pattern": "tz.none"}
    }
