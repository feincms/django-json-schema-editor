from content_editor.models import Region, create_plugin_base
from django.db import models

from django_json_schema_editor.fields import JSONField
from django_json_schema_editor.plugins import JSONPluginBase


def itemgetter(key):
    return lambda value: value.get(key)


class File(models.Model):
    name = models.CharField(max_length=100)

    class Meta:
        verbose_name = "file"

    def __str__(self):
        return self.name


class Thing(models.Model):
    data = JSONField(
        schema={
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "stuff": {"type": "string", "pattern": "^[A-Z]*$"},
                "prose": {"type": "string", "format": "prose"},
                "file": {
                    "type": "string",
                    "format": "foreign_key",
                    "options": {
                        "url": "/admin/testapp/file/?_popup=1&_to_field=id",
                        "model": "testapp.file",
                    },
                },
            },
        },
        foreign_key_descriptions=[("testapp.file", itemgetter("files"))],
    )

    def __str__(self):
        return ""


def get_file_ids(plugin):
    file = plugin.data.get("file")
    if file:
        return [file]
    return []


Thing.register_data_reference(
    File,
    name="files",
    getter=get_file_ids,
)


class Article(models.Model):
    regions = [Region(key="main", title="main")]

    def __str__(self):
        return ""


ArticlePlugin = create_plugin_base(Article)


class JSONPlugin(JSONPluginBase, ArticlePlugin):
    pass


JSONPlugin.register_foreign_key_reference(File, name="files")

Text = JSONPlugin.proxy(
    "text",
    schema={"__str__": "text", "properties": {"text": {"type": "string"}}},
)
# A plugin which is configured entirely by its placement -- there is nothing to
# fill in, so nothing ever writes into its textarea either.
Marker = JSONPlugin.proxy(
    "marker",
    schema={"type": "object", "title": "Marker", "properties": {}},
)
Download = JSONPlugin.proxy(
    "file",
    schema={
        "__str__": "file",
        "properties": {
            "file": {
                "type": "string",
                "format": "foreign_key",
                "options": {
                    "url": "/admin/testapp/file/?_popup=1&_to_field=id",
                    "model": "testapp.file",
                },
            },
        },
    },
    foreign_key_paths={
        "testapp.file": ["file"],
    },
)

# A plugin with nested objects, each of which gets its own object controls.
Gallery = JSONPlugin.proxy(
    "gallery",
    schema={
        "type": "object",
        "title": "Gallery",
        "properties": {
            "title": {"type": "string"},
            "images": {
                "type": "array",
                "title": "Images",
                "items": {
                    "type": "object",
                    "title": "Image",
                    "properties": {
                        "caption": {"type": "string"},
                        "alt": {"type": "string"},
                    },
                },
            },
        },
    },
)


# Plugins with schemas modelled on those of the projects using this package
# heavily, see survey_schemas.py
from testapp import survey_schemas  # noqa: E402


SURVEY_FOREIGN_KEY_PATHS = {
    "unit": ["sequences[*].words[*].audio"],
    "unit_tabs_top": ["sequences[*].words[*].audio"],
    "groups": ["items[*].files[]"],
    "teasers": ["teasers[*].file"],
    "material_list": ["items[*].file"],
}
SURVEY_PLUGINS = {
    key: JSONPlugin.proxy(
        f"survey_{key}",
        schema=schema,
        verbose_name=f"survey {key}",
        foreign_key_paths={"testapp.file": paths}
        if (paths := SURVEY_FOREIGN_KEY_PATHS.get(key))
        else None,
    )
    for key, (schema, _data) in survey_schemas.SURVEY.items()
}

# A plugin whose foreign_key_paths are derived from the schema
Derived = JSONPlugin.proxy(
    "derived",
    schema={
        "type": "object",
        "properties": {
            "file": {
                "type": "string",
                "format": "foreign_key",
                "options": {"model": "testapp.file"},
            },
            "items": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "files": {
                            "type": "array",
                            "items": {
                                "type": "string",
                                "format": "foreign_key",
                                "x-options": {"model": "testapp.File"},
                            },
                        },
                    },
                },
            },
        },
    },
)


# Per-class schemas: the proxy has its own schema for the same field
class Preferences(models.Model):
    SETTINGS_SCHEMA = {
        "type": "object",
        "properties": {"color": {"type": "string"}},
    }

    settings = JSONField(schema="SETTINGS_SCHEMA", blank=True, null=True)

    def __str__(self):
        return ""


class NewsletterPreferences(Preferences):
    SETTINGS_SCHEMA = {
        "type": "object",
        "properties": {
            "frequency": {"type": "string", "enum": ["daily", "weekly"]},
        },
        "required": ["frequency"],
    }

    class Meta:
        proxy = True


class Titled(models.Model):
    data = JSONField(
        schema=lambda model: {
            "type": "object",
            "title": model._meta.verbose_name,
            "properties": {"text": {"type": "string"}},
        },
        blank=True,
        null=True,
    )

    def __str__(self):
        return ""
