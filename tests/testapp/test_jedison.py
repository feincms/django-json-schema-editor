import json
import os

import pytest
from django.contrib.auth.models import User
from django.core import checks
from playwright.sync_api import Error as PlaywrightError, expect

from django_json_schema_editor.fields import JSONField
from django_json_schema_editor.forms import JSONEditorField
from django_json_schema_editor.jedison import legacy_keys, translate_schema
from testapp import models, survey_schemas


os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")


@pytest.fixture
def jedison(settings):
    settings.JSON_SCHEMA_EDITOR_BACKEND = "jedison"


# translate_schema()


@pytest.mark.parametrize(
    ("schema", "expected"),
    [
        (
            {
                "type": "array",
                "format": "table",
                "items": {"type": "object", "properties": {}},
            },
            {
                "type": "array",
                "x-format": "table-object",
                "items": {"type": "object", "properties": {}},
            },
        ),
        (
            {"type": "array", "format": "table", "items": {"type": "string"}},
            {"type": "array", "x-format": "table", "items": {"type": "string"}},
        ),
        (
            {"type": "array", "format": "tabs"},
            {"type": "array", "x-format": "nav-vertical"},
        ),
        (
            {"type": "array", "format": "tabs-top"},
            {"type": "array", "x-format": "nav-horizontal"},
        ),
        (
            {"type": "object", "format": "grid-strict"},
            {"type": "object", "x-format": "grid"},
        ),
        ({"type": "object", "format": "grid"}, {"type": "object", "x-format": "grid"}),
        (
            {"type": "boolean", "format": "checkbox"},
            {"type": "boolean", "x-format": "checkbox"},
        ),
        (
            {
                "type": "array",
                "format": "checkbox",
                "uniqueItems": True,
                "items": {"type": "string", "enum": ["gs", "g", "e"]},
            },
            {
                "type": "array",
                "uniqueItems": True,
                "items": {"type": "string", "enum": ["gs", "g", "e"]},
            },
        ),
        (
            {"type": "string", "format": "textarea"},
            {"type": "string", "x-format": "textarea"},
        ),
        (
            {"type": "string", "format": "radio", "enum": ["a"]},
            {"type": "string", "x-format": "radios", "enum": ["a"]},
        ),
        # Validation formats which are also input types stay
        (
            {"type": "string", "format": "email"},
            {"type": "string", "format": "email", "x-format": "email"},
        ),
        # Formats without equivalent stay as they are
        ({"type": "string", "format": "uri"}, {"type": "string", "format": "uri"}),
        ({"type": "string", "format": "text"}, {"type": "string", "format": "text"}),
        (
            {"type": "string", "propertyOrder": 3},
            {"type": "string", "x-propertyOrder": 3},
        ),
        (
            {"type": "object", "headerTemplate": "Group {{ self.label }}"},
            {"type": "object"},
        ),
        (
            {
                "type": "string",
                "enum": ["a", "b"],
                "options": {"enum_titles": ["A", "B"]},
            },
            {
                "type": "string",
                "enum": ["a", "b"],
                "x-options": {"enumTitles": ["A", "B"]},
            },
        ),
        (
            {"type": "boolean", "options": {"grid_columns": "3", "grid_break": True}},
            {"type": "boolean", "x-options": {"gridColumns": 3}},
        ),
        # The custom formats stay, their options move
        (
            {
                "type": "string",
                "format": "foreign_key",
                "options": {"url": "/x/", "model": "testapp.file"},
            },
            {
                "type": "string",
                "format": "foreign_key",
                "x-options": {"url": "/x/", "model": "testapp.file"},
            },
        ),
        (
            {
                "type": "string",
                "format": "prose",
                "options": {"extensions": {"Bold": True}, "js_modules": ["a"]},
            },
            {
                "type": "string",
                "format": "prose",
                "x-options": {"extensions": {"Bold": True}, "js_modules": ["a"]},
            },
        ),
        # Existing x-options win over translated options
        (
            {
                "type": "string",
                "options": {"enum_titles": ["A"]},
                "x-options": {"enumTitles": ["B"]},
            },
            {"type": "string", "x-options": {"enumTitles": ["B"]}},
        ),
    ],
)
def test_translate_schema(schema, expected):
    assert translate_schema(schema) == expected


@pytest.mark.parametrize(
    ("schema", "expected"),
    [
        ({"properties": {}}, {"type": "object", "properties": {}}),
        ({"items": {"type": "string"}}, {"type": "array", "items": {"type": "string"}}),
        # Nothing to infer from, and explicit types stay
        ({"title": "Anything"}, {"title": "Anything"}),
        ({"type": ["object", "null"], "properties": {}}, None),
    ],
)
def test_translate_schema_infers_type(schema, expected):
    """json-editor infers the type, Jedison would offer a choice of types"""
    assert translate_schema(schema) == (expected or schema)


def test_translate_schema_recurses():
    schema = {
        "type": "object",
        "properties": {
            "a": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"b": {"type": "string", "propertyOrder": 1}},
                },
            },
            "c": {"oneOf": [{"type": "string", "format": "textarea"}]},
        },
        "$defs": {"d": {"type": "boolean", "format": "checkbox"}},
        "default": {"a": [{"format": "table"}]},
    }
    assert translate_schema(schema) == {
        "type": "object",
        "properties": {
            "a": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"b": {"type": "string", "x-propertyOrder": 1}},
                },
            },
            "c": {"oneOf": [{"type": "string", "x-format": "textarea"}]},
        },
        "$defs": {"d": {"type": "boolean", "x-format": "checkbox"}},
        # Values aren't schemas and stay as they are
        "default": {"a": [{"format": "table"}]},
    }
    # The original isn't modified
    assert schema["properties"]["a"]["items"]["properties"]["b"] == {
        "type": "string",
        "propertyOrder": 1,
    }


def test_translate_grid_break():
    """grid_break after a property becomes newRow on the next one"""
    schema = translate_schema(
        {
            "type": "object",
            "format": "grid-strict",
            "properties": {
                "number": {
                    "type": "string",
                    "propertyOrder": 20,
                    "options": {"grid_columns": 2, "grid_break": True},
                },
                "problem": {
                    "type": "string",
                    "propertyOrder": 30,
                    "options": {"grid": {"columnsXs": 6}},
                },
                "icon": {
                    "type": "string",
                    "propertyOrder": 10,
                    "options": {"grid_columns": 2, "grid_break": True},
                },
            },
        }
    )
    assert schema["properties"]["icon"]["x-options"] == {"gridColumns": 2}
    assert schema["properties"]["number"]["x-options"] == {
        "gridColumns": 2,
        "grid": {"newRow": True},
    }
    assert schema["properties"]["problem"]["x-options"] == {
        "grid": {"columnsXs": 6, "newRow": True}
    }


def test_translate_schema_keeps_jedison_schemas():
    schema = translate_schema(survey_schemas.UNIT_SCHEMA)
    assert translate_schema(schema) == schema
    assert legacy_keys(schema) == []


def test_legacy_keys():
    changes = [str(change) for change in legacy_keys(survey_schemas.GROUPS_SCHEMA)]
    assert changes == [
        (
            'properties.type: "options": {"enum_titles": ...}'
            ' -> "x-options": {"enumTitles": ...}'
        ),
        'properties.items.items: "headerTemplate" has no effect, remove it',
        (
            'properties.items.items.properties.label: "propertyOrder"'
            ' -> "x-propertyOrder"'
        ),
        (
            'properties.items.items.properties.files: "propertyOrder"'
            ' -> "x-propertyOrder"'
        ),
        'properties.items.items.properties.files.items: "options" -> "x-options"',
    ]
    assert str(legacy_keys({"type": "object", "format": "grid-strict"})[0]) == (
        '(root): "format": "grid-strict" -> "x-format": "grid"'
    )


# System check


def test_check_plugin(jedison):
    [warning] = models.SURVEY_PLUGINS["teasers"].check()
    assert warning.id == "django_json_schema_editor.W001"
    assert warning.obj is models.SURVEY_PLUGINS["teasers"]
    assert '"format": "table" -> "x-format": "table-object"' in warning.hint
    assert "readthedocs" in warning.hint

    # Plugins without own schema and schemas without json-editor keys are fine
    assert models.JSONPlugin.check() == []
    assert models.Marker.check() == []

    # json-editor infers the type from "properties", Jedison doesn't
    [warning] = models.Text.check()
    assert '(root): no "type" -> "type": "object"' in warning.hint


def test_check_field(jedison):
    field = JSONField(schema={"type": "string", "format": "textarea"})
    field.set_attributes_from_name("data")
    field.model = models.Thing
    [warning] = [error for error in field.check() if error.id.startswith("django_json")]
    assert isinstance(warning, checks.Warning)
    assert warning.obj is field


def test_check_shortens_long_hints(jedison):
    schema = {
        "type": "object",
        "properties": {
            f"p{i}": {"type": "string", "propertyOrder": i} for i in range(30)
        },
    }

    field = JSONField(schema=schema)
    field.set_attributes_from_name("data")
    field.model = models.Thing
    [warning] = [error for error in field.check() if error.id.startswith("django_json")]
    assert "(10 more)" in warning.hint


def test_check_only_with_jedison():
    assert models.SURVEY_PLUGINS["teasers"].check() == []


# Widget


def test_widget_config(jedison, settings):
    settings.LANGUAGE_CODE = "de"
    with pytest.warns(RuntimeWarning, match="json-editor keys"):
        field = JSONEditorField(schema=survey_schemas.TEASERS_SCHEMA)
    html = field.widget.render("data", json.dumps(survey_schemas.TEASERS_DATA))
    assert "jsoneditor" not in str(field.widget.media)
    assert "jedison.umd.js" in str(field.widget.media)
    assert "django_prose_editor/editor.css" in str(field.widget.media)

    config = field.widget.get_editor_config()
    assert config["language"] == "de"
    assert config["schema"]["x-editJsonData"] is True
    assert config["editJsonData"] is False
    assert config["enablePropertiesToggle"] is False
    assert "theme" not in config
    assert config["schema"]["properties"]["teasers"]["x-format"] == "table-object"
    assert "x-format" in html


def test_widget_config_jsoneditor():
    field = JSONEditorField(schema=survey_schemas.TEASERS_SCHEMA)
    config = field.widget.get_editor_config()
    assert config["theme"] == "django"
    assert config["schema"] == survey_schemas.TEASERS_SCHEMA
    assert "jsoneditor.js" in str(field.widget.media)


# Browser tests


def login(page, live_server):
    User.objects.filter(username="admin").delete()
    User.objects.create_superuser("admin", "admin@example.com", "password")
    page.goto(f"{live_server.url}/admin/login/")
    page.fill("#id_username", "admin")
    page.fill("#id_password", "password")
    page.click("input[type=submit]")
    page.wait_for_url(f"{live_server.url}/admin/")


def open_article(page, live_server, article):
    page.goto(f"{live_server.url}/admin/testapp/article/{article.pk}/change/")
    expect(page.locator(".djse-jedison").first).to_be_visible()


def save(page):
    page.click('input[name="_save"]')
    expect(page.locator(".messagelist .success")).to_be_visible()


def create_plugin(key, data=None):
    article = models.Article.objects.create()
    plugin = models.SURVEY_PLUGINS[key].objects.create(
        parent=article,
        region="main",
        ordering=10,
        data=survey_schemas.SURVEY[key][1] if data is None else data,
    )
    return article, plugin


@pytest.mark.django_db
@pytest.mark.e2e
@pytest.mark.parametrize("key", survey_schemas.SURVEY)
def test_round_trip(page, live_server, jedison, key):
    """Saving without edits keeps the data as it is"""
    login(page, live_server)
    article, plugin = create_plugin(key)
    open_article(page, live_server, article)
    page.wait_for_timeout(300)
    save(page)
    plugin.refresh_from_db()
    assert plugin.data == survey_schemas.SURVEY[key][1]


@pytest.mark.django_db
@pytest.mark.e2e
def test_old_data(page, live_server, jedison):
    """
    Keys the schema doesn't know any more stay. Missing properties are shown,
    but only added (all of them) once something is edited.
    """
    login(page, live_server)
    old = {"lead": "Lead", "removed_long_ago": [1, 2]}
    article, plugin = create_plugin("campaign", old)
    open_article(page, live_server, article)
    expect(page.locator("[data-path='#/kicker'] input")).to_have_value("")
    page.wait_for_timeout(300)
    save(page)
    plugin.refresh_from_db()
    assert plugin.data == old

    open_article(page, live_server, article)
    page.locator("[data-path='#/kicker'] input").fill("Kicker")
    page.locator("[data-path='#/kicker'] input").blur()
    save(page)
    plugin.refresh_from_db()
    assert plugin.data == {
        **old,
        "text": "",
        "kicker": "Kicker",
        "cta": "",
        "show": False,
    }


@pytest.mark.django_db
@pytest.mark.e2e
def test_grid(page, live_server, jedison):
    login(page, live_server)
    article, _plugin = create_plugin("grid")
    open_article(page, live_server, article)

    # The first row leaves room for the floated "Edit JSON" button
    row = page.locator(".jedi-row").last.bounding_box()
    narrow = page.locator(".jedi-col", has=page.locator("[data-path='#/enableColor0']"))
    full = page.locator(".jedi-col", has=page.locator("[data-path='#/fullWidth']"))
    prose = page.locator("[data-path='#/fullWidth'] .prose-editor")
    expect(prose).to_be_visible()
    assert narrow.bounding_box()["width"] < row["width"] / 3
    assert full.bounding_box()["width"] == pytest.approx(row["width"], abs=1)
    assert prose.bounding_box()["width"] == pytest.approx(row["width"], abs=1)


@pytest.mark.django_db
@pytest.mark.e2e
def test_table(page, live_server, jedison):
    login(page, live_server)
    article, plugin = create_plugin("key_figures")
    open_article(page, live_server, article)

    figures = page.locator("[data-path='#/figures']")
    figures.locator(".jedi-array-add").first.click()
    rows = figures.locator("tbody tr")
    expect(rows).to_have_count(3)
    rows.nth(2).locator("[data-path$='/value'] input").fill("42")
    rows.nth(2).locator("[data-path$='/label'] input").fill("Answer")
    rows.nth(2).locator("[data-path$='/label'] input").blur()

    # Move the new row up, then delete the first row
    rows.nth(2).locator(".jedi-array-move-up").click()
    page.once("dialog", lambda dialog: dialog.accept())
    rows.nth(0).locator(".jedi-array-delete").click()
    expect(rows).to_have_count(2)

    save(page)
    plugin.refresh_from_db()
    assert [figure["label"] for figure in plugin.data["figures"]] == [
        "Answer",
        "Members",
    ]


@pytest.mark.django_db
@pytest.mark.e2e
@pytest.mark.parametrize("key", ["unit", "unit_tabs_top"])
def test_tabs(page, live_server, jedison, key):
    """Clicking a tab shows its pane, which uses the available width"""
    login(page, live_server)
    article, _plugin = create_plugin(key)
    open_article(page, live_server, article)

    sequences = page.locator("[data-path='#/sequences']")
    first = sequences.locator("[data-path='#/sequences/0/name'] input")
    second = sequences.locator("[data-path='#/sequences/1/name'] input")
    expect(first).to_be_visible()
    expect(second).to_be_hidden()

    sequences.locator(".jedi-nav-link").nth(1).click()
    expect(second).to_be_visible()
    expect(first).to_be_hidden()
    assert page.url.endswith("/change/")

    pane = sequences.locator(".jedi-tab-pane.active")
    pane_width = pane.bounding_box()["width"]
    assert pane_width > sequences.bounding_box()["width"] / 2


@pytest.mark.django_db
@pytest.mark.e2e
def test_foreign_key(page, live_server, jedison):
    login(page, live_server)
    file = models.File.objects.create(name="audio.mp3")
    article, plugin = create_plugin("teasers")
    open_article(page, live_server, article)

    cell = page.locator("[data-path='#/teasers/0/file']")
    with page.expect_popup() as popup_info:
        cell.locator("a.related-lookup").click()
    popup = popup_info.value
    # Choosing the object closes the popup, sometimes before the click returns
    with popup.expect_event("close"):
        try:
            popup.locator("a", has_text="audio.mp3").click()
        except PlaywrightError:
            pass
    expect(cell.locator("input")).to_have_value(str(file.pk))

    save(page)
    plugin.refresh_from_db()
    assert plugin.data["teasers"][0]["file"] == str(file.pk)
    assert list(plugin.files.all()) == [file]

    # The name of the chosen object is shown when editing again
    open_article(page, live_server, article)
    expect(page.locator("[data-path='#/teasers/0/file'] strong")).to_have_text(
        "audio.mp3"
    )


@pytest.mark.django_db
@pytest.mark.e2e
@pytest.mark.parametrize("backend", ["jedison", "jsoneditor"])
def test_foreign_key_description_without_model(page, live_server, settings, backend):
    """The model of foreign keys without one comes from foreign_key_paths"""
    settings.JSON_SCHEMA_EDITOR_BACKEND = backend
    login(page, live_server)
    file = models.File.objects.create(name="worksheet.pdf")
    article, _plugin = create_plugin(
        "material_list", {"items": [{"label": "Worksheet", "file": str(file.pk)}]}
    )
    page.goto(f"{live_server.url}/admin/testapp/article/{article.pk}/change/")
    expect(page.get_by_text("worksheet.pdf", exact=True)).to_be_visible()


@pytest.mark.django_db
@pytest.mark.e2e
def test_prose_save_shortcut(page, live_server, jedison):
    """Ctrl-S right after typing doesn't lose the edit"""
    login(page, live_server)
    article, plugin = create_plugin("unit")
    open_article(page, live_server, article)

    prose = page.locator("[data-path='#/sequences/0/words/1/german'] .ProseMirror")
    expect(prose).to_be_visible()
    prose.click()
    page.keyboard.press("End")
    page.keyboard.type(" und Kater")
    page.keyboard.press("Control+s")
    expect(page.locator(".messagelist .success")).to_be_visible()

    plugin.refresh_from_db()
    assert plugin.data["sequences"][0]["words"][1]["german"] == (
        "<p>Katze und Kater</p>"
    )


@pytest.mark.django_db
@pytest.mark.e2e
def test_added_inline(page, live_server, jedison):
    login(page, live_server)
    article = models.Article.objects.create()
    page.goto(f"{live_server.url}/admin/testapp/article/{article.pk}/change/")

    page.locator(".order-machine-insert-target.last").click()
    page.locator(".plugin-button", has_text="survey key_figures").click()
    figures = page.locator("[data-path='#/figures']")
    expect(figures).to_be_visible()
    figures.locator(".jedi-array-add").first.click()
    figures.locator("[data-path$='/label'] input").fill("Members")

    save(page)
    plugin = models.SURVEY_PLUGINS["key_figures"].objects.get()
    assert plugin.data["figures"][0]["label"] == "Members"


@pytest.mark.django_db
@pytest.mark.e2e
def test_edit_json(page, live_server, jedison):
    login(page, live_server)
    article, plugin = create_plugin("campaign")
    open_article(page, live_server, article)

    # Only the whole value can be edited as JSON
    expect(page.locator(".jedi-json-data-toggle")).to_have_count(1)
    page.locator(".jedi-json-data-toggle").click()
    dialog = page.locator("dialog.jedi-json-data[open]")
    expect(dialog).to_be_visible()
    pasted = {"lead": "Pasted", "text": "", "kicker": "", "cta": "", "show": True}
    dialog.locator("textarea").fill(json.dumps(pasted))
    dialog.locator(".jedi-json-data-save").click()
    expect(dialog).to_be_hidden()
    expect(page.locator("[data-path='#/lead'] textarea")).to_have_value("Pasted")

    save(page)
    plugin.refresh_from_db()
    assert plugin.data == pasted


@pytest.mark.django_db
@pytest.mark.e2e
def test_server_side_validation(page, live_server, jedison):
    login(page, live_server)
    article, plugin = create_plugin("key_figures")
    open_article(page, live_server, article)

    value = page.locator("[data-path='#/figures/0/value'] input")
    value.fill("not a number")
    value.blur()
    page.click('input[name="_save"]')
    expect(page.locator(".errornote")).to_be_visible()

    plugin.refresh_from_db()
    assert plugin.data == survey_schemas.KEY_FIGURES_DATA
