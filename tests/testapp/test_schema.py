import json

from django.core.serializers.json import DjangoJSONEncoder
from django.test import override_settings

from django_json_schema_editor.forms import JSONEditorField
from django_json_schema_editor.schema import (
    admin_lookup_url,
    foreign_key_field,
    schema_with_lookup_urls,
)
from testapp.models import File


def test_admin_lookup_url():
    assert admin_lookup_url(File) == "/admin/testapp/file/?_popup=1&_to_field=id"
    assert (
        admin_lookup_url("testapp.File", {"name__startswith": "a b"})
        == "/admin/testapp/file/?_popup=1&_to_field=id&name__startswith=a+b"
    )
    # Like the admin's raw ID widget
    assert admin_lookup_url(File, lambda: {"name__in": ["a", "b"], "flag": True}) == (
        "/admin/testapp/file/?_popup=1&_to_field=id&name__in=a%2Cb&flag=1"
    )


def test_foreign_key_field():
    field = foreign_key_field(File, title="File", limit_choices_to={"name": "x"})
    assert field["title"] == "File"
    assert field["options"]["model"] == "testapp.file"
    assert (
        json.loads(json.dumps(field, cls=DjangoJSONEncoder))["options"]["url"]
        == "/admin/testapp/file/?_popup=1&_to_field=id&name=x"
    )
    assert "title" not in foreign_key_field("testapp.file")


def test_foreign_key_field_jedison():
    with override_settings(JSON_SCHEMA_EDITOR_BACKEND="jedison"):
        field = foreign_key_field("testapp.file")
    assert "options" not in field
    assert field["x-options"]["model"] == "testapp.file"


def test_foreign_key_field_validates():
    schema = {"type": "object", "properties": {"file": foreign_key_field(File)}}
    field = JSONEditorField(schema=schema)
    assert field.clean('{"file": "1"}') == {"file": "1"}
    config = json.loads(field.widget.get_context("data", "{}", {})["editor_config"])
    assert config["schema"]["properties"]["file"]["options"]["url"] == (
        "/admin/testapp/file/?_popup=1&_to_field=id"
    )


def test_schema_with_lookup_urls():
    schema = {
        "type": "object",
        "properties": {
            "file": {
                "type": "string",
                "format": "foreign_key",
                "options": {"model": "testapp.file"},
            },
            "native": {
                "type": "string",
                "format": "foreign_key",
                "x-options": {"model": "testapp.file"},
            },
            "choice": {
                "anyOf": [
                    {
                        "type": "string",
                        "format": "foreign_key",
                        "options": {"model": "testapp.file"},
                    }
                ]
            },
            "url": {
                "type": "string",
                "format": "foreign_key",
                "options": {"model": "testapp.file", "url": "/elsewhere/"},
            },
            "unknown": {
                "type": "string",
                "format": "foreign_key",
                "options": {"model": "testapp.nothing"},
            },
            # Not registered with the admin
            "permission": {
                "type": "string",
                "format": "foreign_key",
                "options": {"model": "auth.permission"},
            },
            "text": {"type": "string"},
        },
    }
    result = schema_with_lookup_urls(schema)
    props = result["properties"]
    url = "/admin/testapp/file/?_popup=1&_to_field=id"
    assert props["file"]["options"]["url"] == url
    assert props["native"]["x-options"]["url"] == url
    assert props["choice"]["anyOf"][0]["options"]["url"] == url
    assert props["url"] is schema["properties"]["url"]
    assert props["unknown"] is schema["properties"]["unknown"]
    assert props["permission"] is schema["properties"]["permission"]
    assert props["text"] is schema["properties"]["text"]
    # The schema itself is left alone
    assert "url" not in schema["properties"]["file"]["options"]

    unchanged = {"type": "object", "properties": {"text": {"type": "string"}}}
    assert schema_with_lookup_urls(unchanged) is unchanged
