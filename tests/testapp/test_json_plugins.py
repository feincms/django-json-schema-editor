"""Tests for JSON path support in JSONPluginBase."""

from unittest.mock import MagicMock, patch

import pytest
from django.contrib import admin
from django.template import Context, Template
from django.utils.translation import gettext_lazy as _
from playwright.sync_api import expect

from django_json_schema_editor.plugins import (
    JSONPluginBase,
    JSONPluginInline,
    check_foreign_key_paths,
    check_registered_references,
    prefetch_referenced_objects,
    referencing_plugins,
    schema_with_foreign_key_models,
)
from django_json_schema_editor.schema import (
    foreign_key_paths_from_schema,
    normalize_path,
    walk_foreign_keys,
)
from testapp import models
from testapp.test_json_editor import login_admin


class _TestPlugin(JSONPluginBase):
    """Test plugin class for JSON path testing."""

    SCHEMA = {
        "type": "object",
        "title": "Test Plugin",
        "__str__": "title",
        "properties": {
            "title": {"type": "string"},
            "content": {"type": "string"},
        },
    }

    class Meta:
        app_label = "testapp"


class _TestPluginWithoutPath(JSONPluginBase):
    """Test plugin without JSON path but with title."""

    SCHEMA = {
        "type": "object",
        "title": _("Simple Plugin"),
        "properties": {
            "content": {"type": "string"},
        },
    }

    class Meta:
        app_label = "testapp"


class _TestPluginMinimal(JSONPluginBase):
    """Test plugin with minimal schema."""

    SCHEMA = {}

    class Meta:
        app_label = "testapp"


@pytest.mark.django_db
class TestJSONPathSupport:
    """Test JSON path functionality in JSONPluginBase.__str__."""

    def test_str_with_json_path_success(self):
        """Test __str__ method with successful JSON path resolution."""
        plugin = _TestPlugin()
        plugin.data = {"title": "My Title", "content": "Some content"}

        result = str(plugin)

        assert result == "My Title"

    def test_str_with_json_path_exception(self):
        """Test __str__ method when JSON path resolution fails."""
        plugin = _TestPlugin()
        plugin.data = {"content": "Some content"}  # missing "title"
        plugin.type = "test_plugin"

        result = str(plugin)

        # Should fall back to schema title since JSON path fails
        assert result == "Test Plugin"

    def test_str_without_jmespath_module(self):
        """Test __str__ method when jmespath module is not available."""
        with patch("django_json_schema_editor.plugins.jmespath", None):
            plugin = _TestPlugin()
            plugin.data = {"title": "My Title"}
            plugin.type = "test_plugin"

            result = str(plugin)

            # Should fall back to schema title since jsonpath is None
            assert result == "Test Plugin"

    def test_str_with_empty_path_result(self):
        """Test __str__ method when JSON path returns empty string."""
        plugin = _TestPlugin()
        plugin.data = {"title": "", "content": "Some content"}
        plugin.type = "test_plugin"

        result = str(plugin)

        # Should fall back to schema title when path result is empty
        assert result == "Test Plugin"

    def test_str_with_none_path_result(self):
        """Test __str__ method when JSON path returns None."""
        plugin = _TestPlugin()
        plugin.data = {"title": None, "content": "Some content"}
        plugin.type = "test_plugin"

        result = str(plugin)

        # Should fall back to schema title when path result is None
        assert result == "Test Plugin"

    def test_str_fallback_to_schema_title(self):
        """Test __str__ method fallback to schema title."""
        with patch("django_json_schema_editor.plugins.jmespath", None):
            plugin = _TestPluginWithoutPath()
            plugin.data = {"content": "Some content"}
            plugin.type = "simple_plugin"

            result = str(plugin)

            assert result == "Simple Plugin"

    def test_str_minimal_schema_fallback(self):
        """Test __str__ method with minimal schema falls back to type."""
        with patch("django_json_schema_editor.plugins.jmespath", None):
            plugin = _TestPluginMinimal()
            plugin.data = {"content": "Some content"}
            plugin.type = "minimal_plugin"
            plugin._proxy_types_map = {}  # Empty proxy types map

            # Mock parent object
            mock_parent = MagicMock()
            mock_parent._meta.verbose_name = "Parent Object"
            mock_parent.__str__.return_value = "Parent Instance"
            plugin.parent = mock_parent

            result = str(plugin)

            assert result == 'Minimal_plugin on Parent Object "Parent Instance"'

    def test_str_with_proxy_type_fallback(self):
        """Test __str__ method fallback to proxy type verbose name."""

        # Mock proxy type with verbose name
        class MockProxyType:
            class _meta:
                verbose_name = "Mock Proxy Type"

        # Create plugin with no schema title to force proxy type fallback
        plugin = _TestPluginMinimal()  # This has empty schema
        plugin.data = {}
        plugin.type = "test_plugin"
        plugin._proxy_types_map = {"test_plugin": MockProxyType}

        # Mock parent object
        mock_parent = MagicMock()
        mock_parent._meta.verbose_name = "Parent Object"
        mock_parent.__str__.return_value = "Parent Instance"
        plugin.parent = mock_parent

        result = str(plugin)

        assert result == 'Mock Proxy Type on Parent Object "Parent Instance"'

    def test_str_with_valid_path_value_overrides_title(self):
        """Test that valid JSON path value takes precedence over schema title."""
        plugin = _TestPlugin()
        plugin.data = {"title": "Path Value"}

        result = str(plugin)

        # Should use path value, not schema title
        assert result == "Path Value"
        assert result != "Test Plugin"  # Should not fall back to schema title

    def test_str_no_schema_attribute(self):
        """Test __str__ method when SCHEMA attribute is missing."""

        class PluginNoSchema(JSONPluginBase):
            class Meta:
                app_label = "testapp"

        plugin = PluginNoSchema()
        plugin.data = {"content": "test"}
        plugin.type = "no_schema_plugin"
        plugin._proxy_types_map = {}

        # Mock parent object
        mock_parent = MagicMock()
        mock_parent._meta.verbose_name = "Parent Object"
        mock_parent.__str__.return_value = "Parent Instance"
        plugin.parent = mock_parent

        result = str(plugin)

        # Should fall back to type name with parent info
        assert result == 'No_schema_plugin on Parent Object "Parent Instance"'


@pytest.mark.django_db
def test_json_plugin_models():
    article = models.Article.objects.create()
    models.Text.objects.create(
        parent=article, region="main", ordering=10, data={"text": "Hello World"}
    )
    models.Download.objects.create(
        parent=article,
        region="main",
        ordering=20,
        data={"file": models.File.objects.create(name="test.png").pk},
    )

    plugins = list(models.JSONPlugin.get_queryset())

    assert isinstance(plugins[0], models.Text)
    assert isinstance(plugins[1], models.Download)


@pytest.mark.django_db
@pytest.mark.e2e
def test_json_plugin_admin(page, live_server):
    """Test that the JSON editor is loaded in the admin form."""
    login_admin(page, live_server)

    article = models.Article.objects.create()
    models.Text.objects.create(
        parent=article, region="main", ordering=10, data={"text": "Hello World"}
    )
    models.Download.objects.create(
        parent=article,
        region="main",
        ordering=20,
        data={"file": models.File.objects.create(name="test.png").pk},
    )

    page.goto(f"{live_server.url}/admin/testapp/article/{article.pk}/change/")

    # Check that the editor is loaded
    # editor_container = page.locator(".django_json_schema_editor")
    # Fails because locator doesn't like matching multiple elements
    # expect(editor_container).to_be_visible()

    raw_id_field_label = page.locator(".django_json_schema_editor .form-control strong")
    expect(raw_id_field_label).to_contain_text("test.png")


@pytest.mark.django_db
@pytest.mark.e2e
def test_object_controls_popover_stays_inside_editor(page, live_server):
    """Object controls sit in the top right corner of their object and their
    popovers open towards the left so that they stay inside the editor."""
    login_admin(page, live_server)

    article = models.Article.objects.create()
    models.Gallery.objects.create(
        parent=article,
        region="main",
        ordering=10,
        data={"title": "Gallery", "images": [{"caption": "A", "alt": "B"}]},
    )

    page.goto(f"{live_server.url}/admin/testapp/article/{article.pk}/change/")

    def right(box):
        return box["x"] + box["width"]

    for schemapath in ["djse1", "djse1.images.0"]:
        container = page.locator(f"[data-schemapath$='{schemapath}']").first
        controls = container.locator("> .je-object__controls")
        expect(controls).to_be_visible()
        assert (
            abs(right(controls.bounding_box()) - right(container.bounding_box())) <= 2
        )

        controls.locator(".json-editor-btntype-properties").click()
        popover = controls.locator(".je-modal").nth(1)
        expect(popover).to_be_visible()
        assert abs(right(popover.bounding_box()) - right(controls.bounding_box())) <= 2

        # Close the popover again
        controls.locator(".json-editor-btntype-properties").click()
        expect(popover).not_to_be_visible()


@pytest.mark.django_db
def test_proxy_with_single_mixin():
    """Test that proxy accepts a single mixin class."""

    class CustomMixin:
        def custom_method(self):
            return "custom_value"

    ProxyPlugin = models.JSONPlugin.proxy(
        "test_single_mixin",
        schema={"type": "object"},
        mixins=[CustomMixin],
    )

    # Verify mixin is in MRO
    assert CustomMixin in ProxyPlugin.__mro__

    # Create an article and plugin instance
    article = models.Article.objects.create()
    plugin = ProxyPlugin.objects.create(
        parent=article, region="main", ordering=10, data={}
    )

    # Verify mixin method is accessible
    assert plugin.custom_method() == "custom_value"


@pytest.mark.django_db
def test_proxy_with_multiple_mixins():
    """Test that proxy accepts multiple mixin classes."""

    class MixinA:
        def method_a(self):
            return "a"

    class MixinB:
        def method_b(self):
            return "b"

    ProxyPlugin = models.JSONPlugin.proxy(
        "test_multiple_mixins",
        schema={"type": "object"},
        mixins=[MixinA, MixinB],
    )

    # Verify both mixins are in MRO
    assert MixinA in ProxyPlugin.__mro__
    assert MixinB in ProxyPlugin.__mro__

    # Create an article and plugin instance
    article = models.Article.objects.create()
    plugin = ProxyPlugin.objects.create(
        parent=article, region="main", ordering=10, data={}
    )

    # Verify both mixin methods are accessible
    assert plugin.method_a() == "a"
    assert plugin.method_b() == "b"


@pytest.mark.django_db
def test_proxy_mixin_method_resolution_order():
    """Test that mixin MRO follows Python's standard resolution order."""

    class MixinA:
        def shared_method(self):
            return "from_a"

    class MixinB:
        def shared_method(self):
            return "from_b"

    ProxyPlugin = models.JSONPlugin.proxy(
        "test_mro",
        schema={"type": "object"},
        mixins=[MixinA, MixinB],
    )

    # Create an article and plugin instance
    article = models.Article.objects.create()
    plugin = ProxyPlugin.objects.create(
        parent=article, region="main", ordering=10, data={}
    )

    # First mixin should take precedence
    assert plugin.shared_method() == "from_a"


@pytest.mark.django_db
def test_proxy_without_mixins_default():
    """Test that proxy works without mixins parameter (default empty tuple)."""
    ProxyPlugin = models.JSONPlugin.proxy(
        "test_no_mixins",
        schema={"type": "object"},
    )

    # Create an article and plugin instance
    article = models.Article.objects.create()
    plugin = ProxyPlugin.objects.create(
        parent=article, region="main", ordering=10, data={}
    )

    # Should work normally without mixins
    assert plugin.type == "test_no_mixins"


@pytest.mark.django_db
def test_proxy_with_meta_parameter():
    """Test that meta parameter adds to Meta class."""
    ProxyPlugin = models.JSONPlugin.proxy(
        "test_meta",
        schema={"type": "object"},
        meta={"ordering": ["-id"]},
    )

    # Verify meta attribute is set
    assert ProxyPlugin._meta.ordering == ["-id"]


@pytest.mark.django_db
def test_proxy_mixin_with_properties():
    """Test that mixin can add properties to proxy class."""

    class PropertyMixin:
        @property
        def computed_value(self):
            return f"computed_{self.type}"

    ProxyPlugin = models.JSONPlugin.proxy(
        "test_property",
        schema={"type": "object"},
        mixins=[PropertyMixin],
    )

    # Create an article and plugin instance
    article = models.Article.objects.create()
    plugin = ProxyPlugin.objects.create(
        parent=article, region="main", ordering=10, data={}
    )

    assert plugin.computed_value == "computed_test_property"


@pytest.mark.django_db
def test_proxy_mixin_access_to_schema_and_type():
    """Test that mixin can access TYPE and SCHEMA class attributes."""

    class AccessMixin:
        def get_schema_title(self):
            return self.SCHEMA.get("title", "No title")

        def get_type_name(self):
            return self.TYPE

    ProxyPlugin = models.JSONPlugin.proxy(
        "test_access",
        schema={"type": "object", "title": "Test Schema"},
        mixins=[AccessMixin],
    )

    # Create an article and plugin instance
    article = models.Article.objects.create()
    plugin = ProxyPlugin.objects.create(
        parent=article, region="main", ordering=10, data={}
    )

    assert plugin.get_schema_title() == "Test Schema"
    assert plugin.get_type_name() == "test_access"


@pytest.mark.django_db
def test_fieldless_plugin_saves_without_help_from_the_editor(rf, admin_user):
    """
    A plugin without a single field is saveable.

    Nothing ever types into its editor, so the value the inline starts out with
    is the only one it will ever be submitted with.
    """
    request = rf.get("/admin/")
    request.user = admin_user

    article_admin = admin.site._registry[models.Article]
    inline = next(
        inline
        for inline in article_admin.get_inline_instances(request)
        if inline.model is models.Marker
    )
    form_class = inline.get_formset(request).form

    article = models.Article.objects.create()
    form = form_class(
        {
            "parent": article.pk,
            "region": "main",
            "ordering": "10",
            "data": "",
        }
    )
    assert form.is_valid(), form.errors

    marker = form.save()
    assert marker.data == {}
    assert marker.type == "marker"


def test_proxy_is_injected_into_the_module():
    """Proxies are added to the plugin's module so ``manage.py shell`` finds them."""
    assert models.JSONPlugin_text is models.Text
    assert models.JSONPlugin_file is models.Download

    ProxyPlugin = models.JSONPlugin.proxy("test_injection", schema={"type": "object"})
    assert models.JSONPlugin_test_injection is ProxyPlugin


def test_proxy_does_not_overwrite_existing_module_attributes(monkeypatch):
    sentinel = object()
    monkeypatch.setattr(models, "JSONPlugin_test_no_overwrite", sentinel, raising=False)

    ProxyPlugin = models.JSONPlugin.proxy(
        "test_no_overwrite", schema={"type": "object"}
    )
    assert models.JSONPlugin_test_no_overwrite is sentinel
    assert ProxyPlugin is not sentinel


@pytest.mark.django_db
def test_downcast_unknown_type(caplog):
    article = models.Article.objects.create()
    text = models.Text.objects.create(
        parent=article, region="main", ordering=10, data={"text": "Hello"}
    )
    unknown = models.Text.objects.create(
        parent=article, region="main", ordering=20, data={}
    )
    models.JSONPlugin.objects.filter(pk=unknown.pk).update(type="removed")

    with pytest.raises(KeyError, match="'removed'"):
        list(models.JSONPlugin.get_queryset())

    queryset = models.JSONPlugin.objects.downcast(strict=False).order_by("pk")
    assert list(queryset) == [text]
    assert "unknown proxy type 'removed'" in caplog.text


def _fk(**options):
    return {"type": "string", "format": "foreign_key", "options": options}


def test_schema_with_foreign_key_models():
    schema = {
        "type": "object",
        "properties": {
            "file": _fk(url="/files/"),
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"file": _fk(), "other": _fk(model="x.y")},
                },
            },
            "files": {"type": "array", "items": _fk()},
            "native": {"type": "string", "format": "foreign_key", "x-options": {}},
            "text": {"type": "string"},
        },
    }
    result = schema_with_foreign_key_models(
        schema,
        {
            "testapp.File": [
                "file",
                "items[*].file",
                "items[*].other",
                "files[]",
                "native",
                "text",
                "missing.path",
                "items[?file].file",
            ]
        },
    )
    props = result["properties"]
    item_props = props["items"]["items"]["properties"]
    assert props["file"]["options"] == {"url": "/files/", "model": "testapp.file"}
    assert item_props["file"]["options"] == {"model": "testapp.file"}
    # Models set in the schema are kept
    assert item_props["other"]["options"] == {"model": "x.y"}
    assert props["files"]["items"]["options"] == {"model": "testapp.file"}
    assert props["native"]["x-options"] == {"model": "testapp.file"}
    assert "options" not in props["text"]
    # The schema itself is left alone
    assert "model" not in schema["properties"]["file"]["options"]


def test_plugin_inline_adds_foreign_key_models():
    plugin = models.SURVEY_PLUGINS["material_list"]
    inline = JSONPluginInline.create(plugin)(models.Article, admin.site)
    field = inline.formfield_for_dbfield(plugin._meta.get_field("data"), None)
    item = field.widget.editor_config["schema"]["properties"]["items"]["items"]
    assert item["properties"]["file"]["options"]["model"] == "testapp.file"
    assert (
        "model"
        not in plugin.SCHEMA["properties"]["items"]["items"]["properties"]["file"][
            "options"
        ]
    )


def test_walk_foreign_keys():
    schema = {
        "type": "object",
        "properties": {
            "file": _fk(model="testapp.file"),
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "file": _fk(),
                        "files": {"type": "array", "items": _fk(model="x.Y")},
                    },
                },
            },
            "choice": {"anyOf": [_fk(), {"type": "string"}]},
            "unrelated": {"oneOf": [{"type": "string"}, {"type": "integer"}]},
            "not-an-identifier": _fk(),
            "text": {"type": "string"},
        },
        "$defs": {"file": _fk()},
    }
    fields, unsupported = walk_foreign_keys(schema)
    assert [path for path, _field in fields] == [
        "file",
        "items[*].file",
        "items[*].files[*]",
    ]
    assert unsupported == [
        ("choice", "anyOf"),
        ("(root)", "properties.not-an-identifier"),
        ("(root)", "$defs"),
    ]
    assert foreign_key_paths_from_schema(schema) == {
        "testapp.file": ["file"],
        "x.y": ["items[*].files[*]"],
    }


def test_walk_foreign_keys_root_array():
    fields, unsupported = walk_foreign_keys({"type": "array", "items": _fk()})
    assert fields == []
    assert unsupported == [("(root)", "items")]


def test_proxy_derives_foreign_key_paths():
    paths = models.JSONPlugin._proxy_types_foreign_key_paths
    # Explicit paths are kept as they are
    assert paths["file"] == {"testapp.file": ["file"]}
    assert paths["survey_material_list"] == {"testapp.file": ["items[*].file"]}
    # Paths are derived from schemas naming the model
    assert paths["text"] == {}
    assert paths["derived"] == {
        "testapp.file": ["file", "items[*].files[*]"],
    }


def test_derived_paths_match_explicit_paths():
    for key, explicit in models.SURVEY_FOREIGN_KEY_PATHS.items():
        schema = models.SURVEY_PLUGINS[key].SCHEMA
        derived = foreign_key_paths_from_schema(schema).get("testapp.file", [])
        if key == "material_list":
            # Its foreign keys don't name their model
            assert derived == []
        else:
            assert sorted(derived) == sorted(normalize_path(p) for p in explicit)


@pytest.mark.django_db
def test_derived_foreign_key_paths_protect_references():
    file = models.File.objects.create(name="Test")
    article = models.Article.objects.create()
    plugin = models.Derived.objects.create(
        parent=article,
        region="main",
        ordering=10,
        data={"file": str(file.pk), "items": [{"files": [str(file.pk)]}]},
    )
    assert list(plugin.files.all()) == [file]


def _ids(errors):
    return [(error.id.rsplit(".", 1)[1], error.msg) for error in errors]


def test_check_foreign_key_paths():
    schema = {
        "type": "object",
        "properties": {
            "file": _fk(model="testapp.file"),
            "image": _fk(model="testapp.image"),
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {"file": _fk(), "title": {"type": "string"}},
                },
            },
            "uncovered": _fk(),
            "choice": {"anyOf": [_fk(), {"type": "string"}]},
        },
    }
    errors = check_foreign_key_paths(
        schema,
        {
            "testapp.file": [
                "file",
                "image",
                "items[0].file",
                "items[*].title",
                "missing",
                "items[?file].file",
            ],
        },
        None,
    )
    assert [id for id, _msg in _ids(errors)] == [
        "E004",
        "E002",
        "E002",
        "E002",
        "E003",
        "W002",
    ]
    assert "'image'" in errors[0].msg
    assert "'items[*].title'" in errors[1].msg
    assert "'uncovered'" in errors[4].msg
    assert "'anyOf' at 'choice'" in errors[5].msg


def test_check_registered_references():
    class Base:
        _proxy_types_foreign_key_paths = {
            "a": {"testapp.file": ["file"], "testapp.thing": ["thing"]},
            "b": {"testapp.thing": ["thing"], "nothing.here": ["x"]},
        }
        _foreign_key_references = {"testapp.file": "files"}

    assert _ids(check_registered_references(Base)) == [
        (
            "E005",
            (
                "testapp.thing is used in the foreign_key_paths of a, b but"
                " references to it aren't registered."
            ),
        ),
        (
            "E006",
            "The model 'nothing.here' in the foreign_key_paths of b doesn't exist.",
        ),
    ]


def test_plugin_checks_pass():
    assert models.JSONPlugin.check() == []
    for proxy in models.JSONPlugin._proxy_types_map.values():
        assert proxy.check() == []


def test_proxy_types():
    types = models.JSONPlugin.proxy_types()
    assert types["text"] is models.Text
    # A copy
    types.clear()
    assert models.JSONPlugin.proxy_types()
    assert models.JSONPlugin.proxy_for_type("file") is models.Download
    with pytest.raises(KeyError):
        models.JSONPlugin.proxy_for_type("removed")


def test_foreign_key_paths_for_type():
    paths = models.JSONPlugin.foreign_key_paths_for_type("file")
    assert paths == {"testapp.file": ["file"]}
    paths["testapp.file"].append("other")
    assert models.Download.foreign_key_paths_for_type("file") == {
        "testapp.file": ["file"]
    }


def _download(article, file, ordering=10):
    return models.Download.objects.create(
        parent=article, region="main", ordering=ordering, data={"file": str(file.pk)}
    )


@pytest.mark.django_db
def test_referencing():
    file, other = models.File.objects.bulk_create(
        [models.File(name="file"), models.File(name="other")]
    )
    article = models.Article.objects.create()
    download = _download(article, file)
    derived = models.Derived.objects.create(
        parent=article, region="main", ordering=20, data={"file": str(file.pk)}
    )

    assert set(models.JSONPlugin.referencing(file)) == {download, derived}
    assert list(models.Download.referencing(file)) == [download]
    assert list(models.JSONPlugin.referencing(other)) == []

    result = referencing_plugins(file)
    assert list(result) == [models.JSONPlugin]
    assert {p.pk for p in result[models.JSONPlugin]} == {download.pk, derived.pk}
    assert referencing_plugins(article) == {}

    with pytest.raises(ValueError, match="testapp.article"):
        models.JSONPlugin.referencing(article)


@pytest.mark.django_db
def test_referenced_objects(django_assert_num_queries):
    file = models.File.objects.create(name="file")
    article = models.Article.objects.create()
    download = _download(article, file)
    download = models.JSONPlugin.objects.downcast().get(pk=download.pk)

    with django_assert_num_queries(1):
        objects = download.referenced_objects("testapp.file")
        assert objects[str(file.pk)] == file
        assert objects[file.pk] == file
        assert objects.get(file.pk + 1) is None
        assert download.referenced_objects(models.File) is objects

    with django_assert_num_queries(0):
        assert models.Text(data={}).referenced_objects(models.File) == {}
    with django_assert_num_queries(0):
        invalid = models.Download(type="file", data={"file": "abc"})
        assert invalid.referenced_objects(models.File) == {}


@pytest.mark.django_db
def test_prefetch_referenced_objects(django_assert_num_queries):
    files = models.File.objects.bulk_create(
        [models.File(name=str(i)) for i in range(3)]
    )
    article = models.Article.objects.create()
    for i, file in enumerate(files):
        _download(article, file, ordering=i)
    plugins = list(models.JSONPlugin.objects.downcast().order_by("ordering"))

    with django_assert_num_queries(1):
        prefetch_referenced_objects(plugins, "testapp.file")
    with django_assert_num_queries(0):
        for plugin, file in zip(plugins, files):
            assert plugin.referenced_objects(models.File) == {str(file.pk): file}


@pytest.mark.django_db
def test_referenced_objects_template_filters():
    file = models.File.objects.create(name="The file")
    article = models.Article.objects.create()
    download = _download(article, file)
    html = Template(
        "{% load json_schema_editor %}"
        '{% with files=plugin|referenced_objects:"testapp.file" %}'
        "{{ files|lookup:plugin.data.file }}|{{ files|lookup:'0' }}"
        "{% endwith %}"
    ).render(Context({"plugin": download}))
    assert html == "The file|None"
