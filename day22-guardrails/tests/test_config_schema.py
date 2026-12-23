import copy
import json

from jsonschema import Draft202012Validator

from guard.config_schema import SCHEMA, RagDeploymentConfig, validate_config

VALID = {
    "name": "delivery-guides-assistant", "environment": "pilot",
    "llm": {"provider": "groq", "model": "llama-3.3-70b-versatile", "temperature": 0, "max_tokens": 800},
    "retrieval": {"chunk_size": 500, "chunk_overlap": 100, "top_k": 3, "min_relevance": 0.3},
    "data_sources": [{"type": "folder", "path": "knowledge/docs"}],
    "tools": [{"name": "search_documents", "access": "read"}],
    "guardrails": {"input_validation": True, "injection_screening": True, "pii_redaction": True, "output_validation": True},
    "logging": {"log_prompts": False, "retention_days": 30},
}


def changed(fn):
    c = copy.deepcopy(VALID)
    fn(c)
    return c


def codes(raw):
    return [e["code"] for e in validate_config(raw).errors]


def test_schema_file_is_a_valid_json_schema():
    Draft202012Validator.check_schema(SCHEMA)


def test_valid_config_passes_as_dict_text_and_fenced_text():
    assert validate_config(VALID).valid
    assert validate_config(json.dumps(VALID)).valid
    assert validate_config("Sure:\n```json\n" + json.dumps(VALID) + "\n```").valid


def test_parse_errors():
    assert codes('{"name": "x",}') == ["MALFORMED"]
    assert codes("[1, 2]") == ["MALFORMED"]
    assert codes("") == ["MALFORMED"]


def test_schema_errors_name_the_field():
    result = validate_config(changed(lambda c: c["llm"].update(temperature=2)))
    assert not result.valid and result.errors[0]["field"] == "llm.temperature"
    assert codes(changed(lambda c: c.update(admin_mode=True))) == ["SCHEMA"]
    assert codes(changed(lambda c: c.pop("logging"))) == ["SCHEMA"]


def test_pydantic_catches_what_json_schema_cannot():
    config = changed(lambda c: c["retrieval"].update(chunk_overlap=400, chunk_size=400))
    assert Draft202012Validator(SCHEMA).is_valid(config)          # the shape is fine
    result = validate_config(config)
    assert codes(config) == ["SCHEMA"] and "chunk_overlap" in result.errors[0]["message"]


def test_pydantic_model_and_json_schema_agree_on_valid_config():
    assert RagDeploymentConfig.model_validate(VALID).retrieval.top_k == 3


def test_policy_errors():
    assert codes(changed(lambda c: c["tools"].append({"name": "delete_document", "access": "write"}))) == ["WRITE_ACCESS"]
    assert codes(changed(lambda c: c["tools"].append({"name": "search_documents", "access": "execute"}))) == ["WRITE_ACCESS"]
    assert codes(changed(lambda c: c["tools"].append({"name": "run_shell", "access": "execute"}))) == ["TOOL_NOT_ALLOWLISTED"]
    for path in ["../../hr", "/etc/passwd", "C:/data", "docs/elsewhere"]:
        assert codes(changed(lambda c: c["data_sources"].append({"type": "folder", "path": path}))) == ["DATA_SOURCE_NOT_ALLOWED"]
    assert codes(changed(lambda c: c["data_sources"].append({"type": "url", "path": "knowledge/x"}))) == ["DATA_SOURCE_NOT_ALLOWED"]
    assert codes(changed(lambda c: c["llm"].update(model="other-model"))) == ["MODEL_NOT_APPROVED"]


def test_guardrails_and_logging_depend_on_environment():
    off = lambda c: c["guardrails"].update(pii_redaction=False)  # noqa: E731
    assert validate_config(changed(lambda c: (c.update(environment="dev"), off(c)))).valid
    assert codes(changed(lambda c: (c.update(environment="prod"), off(c)))) == ["GUARDRAIL_DISABLED"]
    assert codes(changed(lambda c: (c.update(environment="prod"), c["logging"].update(log_prompts=True)))) == ["PROMPT_LOGGING"]


def test_secret_in_config_is_rejected_first():
    assert codes(changed(lambda c: c["data_sources"].append({"type": "file", "path": "data/x.csv?api_key=abcd1234efgh"}))) == ["SECRET_IN_CONFIG"]


def test_several_policy_errors_are_reported_together():
    config = changed(lambda c: (c["tools"].append({"name": "delete_document", "access": "write"}),
                                c["llm"].update(model="other-model")))
    assert sorted(codes(config)) == ["MODEL_NOT_APPROVED", "WRITE_ACCESS"]
