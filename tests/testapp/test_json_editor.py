import json
import os

import pytest
from django import forms
from django.contrib import admin
from django.contrib.auth.models import User
from django.core.exceptions import ValidationError
from django.db.models.deletion import ProtectedError
from playwright.sync_api import expect

from django_json_schema_editor import forms as editor_forms
from django_json_schema_editor.forms import (
    JSONEditorField,
    JSONEditorWidget,
    empty_value_for_schema,
    resolve_foreign_key_descriptions,
)
from testapp import models
from testapp.models import Article, Download, File, Thing


# Set Django async unsafe to allow database operations in tests
os.environ.setdefault("DJANGO_ALLOW_ASYNC_UNSAFE", "true")


def login_admin(page, live_server):
    """Helper function to login as admin."""
    # Delete any existing superusers with the same username to avoid conflicts
    User.objects.filter(username="admin").delete()

    User.objects.create_superuser("admin", "admin@example.com", "password")
    page.goto(f"{live_server.url}/admin/login/")
    page.fill("#id_username", "admin")
    page.fill("#id_password", "password")
    page.click("input[type=submit]")
    page.wait_for_url(f"{live_server.url}/admin/")


def save_admin(page):
    """Submit the admin form and wait until the object has been saved."""
    page.click('input[name="_save"]')
    expect(page.locator(".messagelist .success")).to_be_visible()


@pytest.mark.django_db
@pytest.mark.e2e
def test_json_editor_admin_form(page, live_server):
    """Test that the JSON editor is loaded in the admin form."""
    login_admin(page, live_server)

    # Go to the add page
    page.goto(f"{live_server.url}/admin/testapp/thing/add/")

    # Check that the prose editor is loaded
    editor_container = page.locator(".django_json_schema_editor")
    expect(editor_container).to_be_visible()


@pytest.mark.django_db
@pytest.mark.e2e
def test_json_editor_prose(page, live_server):
    """Test that prose editor loads and displays content correctly."""
    login_admin(page, live_server)

    thing = Thing.objects.create(
        data={
            "text": "Hello World",
            "prose": "<strong>Prose</strong> is <em>fine</em>",
        }
    )

    # Go to the change page
    page.goto(f"{live_server.url}/admin/testapp/thing/{thing.pk}/change/")

    # Check that the prose editor is loaded
    editor_container = page.locator(".django_json_schema_editor")
    expect(editor_container).to_be_visible()

    # Check that the prose editor contains the expected content
    prose_container = page.locator(".prose-editor")
    expect(prose_container).to_be_visible()

    # Wait for the editor to fully initialize
    page.wait_for_timeout(1000)

    # Verify the hidden textarea with our JSON data
    textarea = page.locator("textarea#id_data")
    # The textarea is hidden, so we don't check visibility
    textarea_value = textarea.input_value()
    textarea_json = page.evaluate("value => JSON.parse(value)", textarea_value)
    assert textarea_json["text"] == "Hello World"
    assert textarea_json["prose"] == "<strong>Prose</strong> is <em>fine</em>"

    # Find the JSON editor object container
    editor_container = page.locator(".je-object__container")
    expect(editor_container).to_be_visible()

    # Check for the text field using the exact ID from the HTML
    text_input = page.locator('input[id*="[text]"]')
    expect(text_input).to_be_visible()
    expect(text_input).to_have_value("Hello World")

    # Check for the prose content using the exact selector from the HTML
    prose_editor = page.locator(".prose-editor .ProseMirror")
    expect(prose_editor).to_be_visible()

    # Check if the prose editor contains our expected text
    expect(prose_editor).to_contain_text("Prose is fine")

    # Verify the HTML content
    prose_html = prose_editor.inner_html()
    assert "<strong>Prose</strong>" in prose_html
    assert "<em>fine</em>" in prose_html


@pytest.mark.django_db
@pytest.mark.e2e
def test_json_editor_edit_save(page, live_server):
    """Test editing and saving content in the JSON editor."""
    login_admin(page, live_server)

    thing = Thing.objects.create(
        data={
            "text": "Original text",
            "prose": "Original prose",
            "file": File.objects.create(name="file-42.png").pk,
        }
    )

    # Go to the change page
    page.goto(f"{live_server.url}/admin/testapp/thing/{thing.pk}/change/")
    page.wait_for_timeout(1000)  # Wait for editor to initialize

    # Edit the regular text field
    text_input = page.locator('input[id*="[text]"]')
    expect(text_input).to_be_visible()
    text_input.fill("Updated text")

    # Edit the prose field - focus on the element first
    prose_editor = page.locator(".prose-editor .ProseMirror")
    expect(prose_editor).to_be_visible()
    prose_editor.click()

    # Clear the content and type new content
    page.keyboard.press("ControlOrMeta+A")
    page.keyboard.press("Delete")
    page.keyboard.type("New prose content")

    # Submit the form to save changes
    save_admin(page)

    # Navigate back to the object to verify the changes were saved
    page.goto(f"{live_server.url}/admin/testapp/thing/{thing.pk}/change/")
    page.wait_for_timeout(1000)

    # Verify text field was updated
    text_input = page.locator('input[id*="[text]"]')
    expect(text_input).to_have_value("Updated text")

    # Verify prose field was updated
    prose_editor = page.locator(".prose-editor .ProseMirror")
    expect(prose_editor).to_contain_text("New prose content")

    # Verify the underlying JSON data
    textarea = page.locator("textarea#id_data")
    textarea_value = textarea.input_value()
    textarea_json = page.evaluate("value => JSON.parse(value)", textarea_value)
    assert textarea_json["text"] == "Updated text"
    assert "New prose content" in textarea_json["prose"]

    raw_id_field_label = page.locator(".django_json_schema_editor .form-control strong")
    expect(raw_id_field_label).to_contain_text("file-42.png")


@pytest.mark.django_db
@pytest.mark.e2e
def test_json_editor_display(page, live_server):
    """Test that the JSON schema editor correctly displays data."""
    login_admin(page, live_server)

    # Create a test object directly via Django model
    test_data = {"text": "Test text field", "prose": "<p>Test prose content</p>"}
    Thing.objects.create(data=test_data)

    # Go directly to the edit page for the first Thing object
    thing = Thing.objects.first()
    page.goto(f"{live_server.url}/admin/testapp/thing/{thing.pk}/change/")

    # Wait for editor to initialize
    page.wait_for_timeout(1000)

    # Verify that text field displays our test data
    text_input = page.locator('input[id*="[text]"]')
    expect(text_input).to_be_visible()
    expect(text_input).to_have_value("Test text field")

    # Verify that prose field contains our test content
    prose_editor = page.locator(".prose-editor .ProseMirror")
    expect(prose_editor).to_be_visible()
    expect(prose_editor).to_contain_text("Test prose content")


@pytest.mark.django_db
@pytest.mark.e2e
def test_json_editor_ui_elements(page, live_server):
    """Test UI elements of the JSON editor like toolbar buttons."""
    login_admin(page, live_server)

    # Go to the add page
    page.goto(f"{live_server.url}/admin/testapp/thing/add/")
    page.wait_for_timeout(1000)  # Wait for editor to initialize

    # Verify the editor has loaded and the UI elements are present

    # Prose editor toolbar should be visible
    toolbar = page.locator(".prose-menubar")
    expect(toolbar).to_be_visible()

    # Check that formatting buttons exist and are visible
    expect(page.locator(".prose-menubar__button[title='bold']")).to_be_visible()
    expect(page.locator(".prose-menubar__button[title='italic']")).to_be_visible()
    expect(page.locator(".prose-menubar__button[title='underline']")).to_be_visible()

    # Verify the text editor field is present
    text_input = page.locator('input[id*="[text]"]')
    expect(text_input).to_be_visible()

    # Focus on the prose editor
    prose_editor = page.locator(".prose-editor .ProseMirror")
    expect(prose_editor).to_be_visible()
    prose_editor.click()

    # Type some text
    page.keyboard.type("Testing formatting")

    # Select the text
    page.keyboard.press("ControlOrMeta+A")

    # Click the bold button in the prose editor toolbar
    bold_button = page.locator(".prose-menubar__button[title='bold']")
    bold_button.click()

    # Verify the text is now bold (check in the DOM)
    prose_html = prose_editor.inner_html()
    assert "<strong>Testing formatting</strong>" in prose_html


@pytest.mark.django_db
def test_data_references():
    """Test that references to files are protected from deletion."""
    # Create test files
    files = [File.objects.create(name=f"file-{i}.png") for i in range(1, 5)]

    # Create a Thing object with a reference to the first file
    thing = Thing.objects.create(
        data={
            "text": "Test with file reference",
            "prose": "This references a file",
            "file": str(files[0].pk),
        }
    )

    # Verify the reference is stored correctly
    assert thing.data["file"] == str(files[0].pk)

    # Verify the file is protected from deletion
    with pytest.raises(ProtectedError):
        files[0].delete()

    # Verify other files (not referenced) can be deleted
    files[1].delete()
    assert File.objects.count() == 3

    # Modify the Thing to reference a different file
    thing.data["file"] = str(files[2].pk)
    thing.save()

    # Now the first file should be deletable, but the third should be protected
    files[0].delete()
    assert File.objects.count() == 2

    with pytest.raises(ProtectedError):
        files[2].delete()


@pytest.mark.django_db
@pytest.mark.e2e
def test_foreign_key_selector(page, live_server):
    """Test that the foreign key selector works properly in the UI."""
    login_admin(page, live_server)

    # Create some files for selection
    files = [File.objects.create(name=f"test-file-{i}") for i in range(1, 4)]

    # Go to the add page for a Thing
    page.goto(f"{live_server.url}/admin/testapp/thing/add/")
    page.wait_for_timeout(1000)  # Wait for the editor to initialize

    # Verify the foreign key field label is visible
    file_label = page.locator('label.je-form-input-label:has-text("file")')
    expect(file_label).to_be_visible()

    # Locate the foreign key input field
    foreign_key_input = page.locator(".vForeignKeyRawIdAdminField")
    expect(foreign_key_input).to_be_visible()

    # Lookup button should be visible
    lookup_button = page.locator("a.related-lookup")
    expect(lookup_button).to_be_visible()

    # Test with pre-populated data
    # Create a Thing with a file reference
    thing = Thing.objects.create(
        data={
            "text": "ForeignKey test",
            "prose": "Testing file reference",
            "file": str(files[0].pk),
        }
    )

    # Go to the edit page
    page.goto(f"{live_server.url}/admin/testapp/thing/{thing.pk}/change/")
    page.wait_for_timeout(1000)

    # Take a screenshot to debug the populated view
    screenshot_dir = "/tmp/playwright_screenshots"

    os.makedirs(screenshot_dir, exist_ok=True)
    page.screenshot(path=f"{screenshot_dir}/foreign_key_edit_test.png", full_page=True)

    # Verify the foreign key field label is visible
    file_label = page.locator('label.je-form-input-label:has-text("file")')
    expect(file_label).to_be_visible()

    # Now the input field should have a value
    foreign_key_input = page.locator(".vForeignKeyRawIdAdminField")
    expect(foreign_key_input).to_be_visible()
    expect(foreign_key_input).to_have_value(str(files[0].pk))

    # The related lookup link should still be visible
    lookup_button = page.locator("a.related-lookup")
    expect(lookup_button).to_be_visible()

    # There might be a strong element showing the file name, but it's not always visible
    # We've successfully verified the input field has the correct value

    # Save the form to check if the foreign key is properly stored
    save_admin(page)

    # Verify the data in the database
    thing.refresh_from_db()
    assert thing.data["file"] == str(files[0].pk)

    # We cannot test clicking the lookup button because it opens a popup window,
    # but we've verified the core UI elements are present and working correctly


@pytest.mark.django_db
def test_valid_foreign_key_references():
    """Test that valid foreign key references work correctly."""
    # Create test files
    file1 = File.objects.create(name="valid-file-1.txt")
    file2 = File.objects.create(name="valid-file-2.txt")

    # Test with valid single reference
    thing = Thing.objects.create(
        data={
            "text": "Valid reference test",
            "file": str(file1.pk),
        }
    )

    # Should not raise any validation errors
    thing.full_clean()

    # Test updating to another valid reference
    thing.data["file"] = str(file2.pk)
    thing.save()
    thing.full_clean()  # Should still be valid


@pytest.mark.django_db
def test_invalid_nonexistent_foreign_key_references():
    """Test that references to non-existent primary keys raise ValidationError."""
    # Create a file for context
    File.objects.create(name="existing-file.txt")

    # Test with non-existent primary key
    thing = Thing.objects.create(
        data={
            "text": "Invalid reference test",
            "file": "-1",  # Non-existent PK
        }
    )

    # Should raise ValidationError during full_clean
    with pytest.raises(ValidationError) as exc_info:
        thing.full_clean()

    error_message = str(exc_info.value)
    assert "Some of the references are invalid" in error_message
    assert "-1" in error_message

    thing.delete()


@pytest.mark.django_db
def test_invalid_unparseable_foreign_key_references():
    """Test that unparseable primary key values raise ValidationError."""
    # Create a file for context
    File.objects.create(name="existing-file.txt")

    # Test with unparseable primary key
    thing = Thing.objects.create(
        data={
            "text": "Unparseable reference test",
            "file": "asdf",  # Unparseable as integer PK
        }
    )

    # Should raise ValidationError during full_clean
    with pytest.raises(ValidationError) as exc_info:
        thing.full_clean()

    error_message = str(exc_info.value)
    assert "Some of the references are invalid" in error_message
    assert "asdf" in error_message

    thing.delete()


@pytest.mark.django_db
def test_paths_to_pks_unparseable_value():
    """Unparseable FK via paths_to_pks must not crash on save, must report a
    proper ValidationError on full_clean, and must not affect valid references."""
    article = Article.objects.create()
    real_file = File.objects.create(name="real.txt")

    # Valid reference: save must create a DB reference and validation must pass
    valid_plugin = Download.objects.create(
        parent=article, region="main", ordering=10, data={"file": real_file.pk}
    )
    valid_plugin.full_clean()
    assert valid_plugin.files.filter(pk=real_file.pk).exists()

    # Invalid reference: save must not crash; full_clean must report the right error
    invalid_plugin = Download.objects.create(
        parent=article, region="main", ordering=20, data={"file": "not-an-integer"}
    )
    with pytest.raises(ValidationError) as exc_info:
        invalid_plugin.full_clean()
    error = str(exc_info.value)
    assert "Some of the references are invalid" in error
    assert "not-an-integer" in error

    # Valid reference is unaffected
    assert valid_plugin.files.filter(pk=real_file.pk).exists()


@pytest.mark.django_db
def test_empty_and_null_foreign_key_references():
    """Test that empty/null references are handled gracefully."""
    # Test with empty string
    thing1 = Thing.objects.create(
        data={
            "text": "Empty reference test",
            "file": "",  # Empty string should be fine
        }
    )

    # Should not raise any validation errors
    thing1.full_clean()

    # Test with null/None
    thing2 = Thing.objects.create(
        data={
            "text": "Null reference test",
            "file": None,  # None should be fine
        }
    )

    # Should not raise any validation errors
    thing2.full_clean()

    # Test with missing field entirely
    thing3 = Thing.objects.create(
        data={
            "text": "Missing field test",
            # No "file" field at all
        }
    )

    # Should not raise any validation errors
    thing3.full_clean()


@pytest.mark.django_db
def test_resolve_foreign_key_descriptions_error_handling():
    """Test that resolve_foreign_key_descriptions handles invalid PKs gracefully."""
    # Create a test file
    file1 = File.objects.create(name="test-file.txt")

    # Test with valid primary keys
    result = resolve_foreign_key_descriptions(File, [str(file1.pk)])
    assert f"testapp.file:{file1.pk}" in result
    assert result[f"testapp.file:{file1.pk}"] == "test-file.txt"

    # Test with mix of valid and invalid primary keys
    result = resolve_foreign_key_descriptions(File, [str(file1.pk), "asdf", "-1"])
    # Should return empty dict due to ValueError/TypeError in the mixed case
    assert result == {}

    # Test with only invalid primary keys
    result = resolve_foreign_key_descriptions(File, ["asdf", "xyz"])
    assert result == {}

    # Test with empty list
    result = resolve_foreign_key_descriptions(File, [])
    assert result == {}

    # Test with None
    result = resolve_foreign_key_descriptions(File, None)
    assert result == {}


@pytest.mark.django_db
def test_foreign_key_validation_with_string_pks():
    """Test validation works correctly with string primary keys."""
    # Note: File model uses integer PKs, but we test the conversion logic

    # Create files with known integer PKs
    file1 = File.objects.create(name="string-pk-test-1.txt")
    file2 = File.objects.create(name="string-pk-test-2.txt")

    # Test with string representations of valid integer PKs
    thing = Thing.objects.create(
        data={
            "text": "String PK test",
            "file": str(file1.pk),  # String representation of int PK
        }
    )

    # Should not raise validation errors
    thing.full_clean()

    # Test updating to different valid string PK
    thing.data["file"] = str(file2.pk)
    thing.save()
    thing.full_clean()


@pytest.mark.django_db
def test_foreign_key_validation_edge_cases():
    """Test edge cases in foreign key validation."""
    # Test with boolean False (falsy, should be treated as unset)
    thing1 = Thing.objects.create(
        data={
            "text": "Boolean False PK test",
            "file": False,  # Boolean False, falsy
        }
    )

    # Should NOT raise ValidationError since falsy values are treated as unset
    thing1.full_clean()  # Should pass without error

    # Test with integer 0 (also falsy, should be treated as unset)
    thing2 = Thing.objects.create(
        data={
            "text": "Integer zero PK test",
            "file": 0,  # Integer 0, falsy
        }
    )

    # Should NOT raise ValidationError since falsy values are treated as unset
    thing2.full_clean()  # Should pass without error

    # Test with boolean True (truthy, should be validated)
    thing3 = Thing(
        data={
            "text": "Boolean True PK test",
            "file": True,  # Boolean True, truthy but invalid
        }
    )

    # Should raise ValidationError (True is truthy but likely not a valid PK)
    with pytest.raises(ValidationError):
        thing3.full_clean()


@pytest.mark.django_db
def test_validation():
    class ThingForm(forms.ModelForm):
        class Meta:
            model = Thing
            fields = ["data"]

    form = ThingForm({"data": json.dumps({"stuff": "123"})})
    assert not form.is_valid()
    assert "data.stuff must match pattern" in str(form.errors)


def test_empty_value_for_schema():
    assert empty_value_for_schema(None) is None
    assert empty_value_for_schema({}) is None
    assert empty_value_for_schema({"type": "object"}) == {}
    assert empty_value_for_schema({"type": "array"}) == []
    # Nothing sensible to substitute for these.
    assert empty_value_for_schema({"type": "string"}) is None
    assert empty_value_for_schema({"properties": {"text": {"type": "string"}}}) is None
    # Schemas which are happy with None keep it.
    assert empty_value_for_schema({"type": ["object", "null"]}) is None
    # ... and a schema which says what it wants gets that.
    assert empty_value_for_schema({"type": "object", "default": {"a": 1}}) == {"a": 1}


def test_blank_field_uses_the_schemas_emptiness():
    """
    An empty field must not be rejected for not being an object.

    The editor only writes into the textarea once it is ready, so a field which
    may be left empty may really arrive empty -- through no fault of whoever
    submitted the form.
    """

    class Form(forms.Form):
        data = JSONEditorField(
            schema={"type": "object", "properties": {}}, required=False
        )

    form = Form({"data": ""})
    assert form.is_valid(), form.errors
    assert form.cleaned_data["data"] == {}


def test_blank_field_without_an_emptiness_skips_validation():
    """There is nothing to substitute for a blank string field, so don't try."""

    class Form(forms.Form):
        data = JSONEditorField(schema={"type": "string"}, required=False)

    form = Form({"data": ""})
    assert form.is_valid(), form.errors
    assert form.cleaned_data["data"] is None


def test_required_field_still_requires_a_value():
    class Form(forms.Form):
        data = JSONEditorField(schema={"type": "object", "properties": {}})

    form = Form({"data": ""})
    assert not form.is_valid()
    assert form.errors == {"data": ["This field is required."]}


def test_data_reference_models_are_injected_into_the_module():
    """Reference models are added to the JSON model's module for ``manage.py shell``."""
    assert models.thing_testapp_file_ref is Thing.files.through
    assert models.jsonplugin_testapp_file_ref is models.JSONPlugin.files.through


@pytest.mark.parametrize("prose_editor", [True, False])
def test_widget_media_prose_editor(monkeypatch, prose_editor):
    """The prose editor plugin is only loaded when django-prose-editor is
    available, since its imports couldn't be resolved otherwise."""
    if not prose_editor:
        monkeypatch.setattr(editor_forms, "importmap", None)
    media = str(JSONEditorWidget().media)
    assert ("prose_editor.js" in media) is prose_editor
    assert ("django-prose-editor/configurable" in media) is prose_editor


PROSE_TEXTAREAS = {
    "jsoneditor": "textarea[name$='[prose]']",
    "jedison": "[data-path='#/prose'] textarea",
}


def open_thing_with_prose_below_the_fold(page, live_server, backend):
    login_admin(page, live_server)
    thing = Thing.objects.create(data={"text": "Hello", "prose": "<p>Lazy</p>"})
    page.set_viewport_size({"width": 1280, "height": 100})
    page.goto(f"{live_server.url}/admin/testapp/thing/{thing.pk}/change/")
    textarea = page.locator(PROSE_TEXTAREAS[backend])
    expect(textarea).to_be_attached()
    expect(page.locator(".prose-editor")).to_have_count(0)
    return thing, textarea


@pytest.mark.django_db
@pytest.mark.e2e
@pytest.mark.parametrize("backend", ["jsoneditor", "jedison"])
def test_prose_lazy_initialization_on_scroll(page, live_server, settings, backend):
    """Prose editors are only created when they come near the viewport"""
    settings.JSON_SCHEMA_EDITOR_BACKEND = backend
    thing, textarea = open_thing_with_prose_below_the_fold(page, live_server, backend)

    textarea.scroll_into_view_if_needed()
    prose = page.locator(".prose-editor .ProseMirror")
    expect(prose).to_contain_text("Lazy")
    prose.click()
    page.keyboard.press("End")
    page.keyboard.type(" loaded")
    save_admin(page)

    thing.refresh_from_db()
    assert thing.data["prose"] == "<p>Lazy loaded</p>"


@pytest.mark.django_db
@pytest.mark.e2e
@pytest.mark.parametrize("backend", ["jsoneditor", "jedison"])
def test_prose_lazy_initialization_on_focus(page, live_server, settings, backend):
    """Focusing a textarea without a prose editor creates and focuses it"""
    settings.JSON_SCHEMA_EDITOR_BACKEND = backend
    _thing, textarea = open_thing_with_prose_below_the_fold(page, live_server, backend)

    # Focus without scrolling, e.g. by tabbing into the field
    textarea.evaluate("el => el.focus({preventScroll: true})")
    expect(page.locator(".prose-editor .ProseMirror")).to_be_focused()


def _schema_of_admin_form(model, rf, admin_user):
    request = rf.get("/")
    request.user = admin_user
    form = admin.site._registry[model].get_form(request)()
    return form.fields["settings"]._schema


@pytest.mark.django_db
def test_per_class_schema(rf, admin_user):
    field = models.Preferences._meta.get_field("settings")
    assert field.get_schema() is models.Preferences.SETTINGS_SCHEMA
    assert (
        field.get_schema(models.NewsletterPreferences)
        is models.NewsletterPreferences.SETTINGS_SCHEMA
    )
    assert field.formfield()._schema is models.Preferences.SETTINGS_SCHEMA
    assert (
        field.formfield(model=models.NewsletterPreferences)._schema
        is models.NewsletterPreferences.SETTINGS_SCHEMA
    )
    assert (
        _schema_of_admin_form(models.NewsletterPreferences, rf, admin_user)
        is models.NewsletterPreferences.SETTINGS_SCHEMA
    )
    assert (
        _schema_of_admin_form(models.Preferences, rf, admin_user)
        is models.Preferences.SETTINGS_SCHEMA
    )
    form_field = field.formfield(model=models.NewsletterPreferences)
    with pytest.raises(ValidationError):
        form_field.clean('{"frequency": "hourly"}')
    assert form_field.clean('{"frequency": "daily"}') == {"frequency": "daily"}


def test_callable_schema():
    field = models.Titled._meta.get_field("data")
    assert field.get_schema()["title"] == "titled"
    assert field.formfield()._schema["title"] == "titled"


def test_per_class_schema_checks(settings, monkeypatch):
    field = models.Preferences._meta.get_field("settings")
    assert field.check() == []

    settings.JSON_SCHEMA_EDITOR_BACKEND = "jedison"
    monkeypatch.setattr(
        models.NewsletterPreferences,
        "SETTINGS_SCHEMA",
        {
            "type": "object",
            "properties": {"text": {"type": "string", "format": "textarea"}},
        },
    )
    errors = field.check()
    assert [(e.id, e.obj) for e in errors] == [
        ("django_json_schema_editor.W001", models.NewsletterPreferences)
    ]

    monkeypatch.setattr(field, "_schema", "MISSING")
    assert [e.id for e in field.check()] == ["django_json_schema_editor.E007"]


def test_callable_schema_checks(settings, monkeypatch):
    field = models.Titled._meta.get_field("data")
    assert field.check() == []
    settings.JSON_SCHEMA_EDITOR_BACKEND = "jedison"
    monkeypatch.setattr(
        field, "_schema", lambda model: {"type": "object", "propertyOrder": 1}
    )
    assert [e.id for e in field.check()] == ["django_json_schema_editor.W001"]
