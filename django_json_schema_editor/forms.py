import json
import warnings
from copy import deepcopy

import fastjsonschema
from django import forms
from django.apps import apps
from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.serializers.json import DjangoJSONEncoder
from django.utils.text import Truncator
from django.utils.translation import get_language
from js_asset import Media, Script

from django_json_schema_editor.jedison import (
    get_backend,
    legacy_keys,
    translate_schema,
)
from django_json_schema_editor.schema import schema_with_lookup_urls


# Our prose editor plugin (``prose_editor.js``) imports
# "django-prose-editor/configurable", which in turn imports
# "django-prose-editor/editor". Reuse django-prose-editor's own import map (it
# maps both) so we never duplicate or drift from its static paths.
# ``js_asset.Media`` merges it with any other import maps on the page into a
# single ``<script type="importmap">``. When django-prose-editor is not
# installed the integration is disabled: the plugin isn't loaded at all, since
# its imports couldn't be resolved.
try:
    from django_prose_editor.widgets import importmap, prose_editor_admin_media
except ImportError:
    importmap = prose_editor_admin_media = None


DEFAULT_CONFIG = getattr(
    settings,
    "JSONEDITORWIDGET_DEFAULT_CONFIG",
    {
        # "disable_properties": True,
        "disable_collapse": True,
        # "disable_edit_json": True,
        "display_required_only": False,
        "theme": "django",
        "iconlib": "django",
    },
)


# Options for Jedison. The theme, the custom editors and the language are added
# by ``jedison/widget.js``.
JEDISON_DEFAULT_CONFIG = {
    # "Edit JSON" is only offered for the whole value, see get_editor_config()
    "editJsonData": False,
    "enablePropertiesToggle": False,
    "objectAdd": False,
    # Show properties which are missing in old data (instead of hiding them,
    # which would require the "Properties" dialog to add them)
    "keepMissingSchemaFields": True,
    "enableCollapseToggle": False,
    "assertFormat": False,
    # Titles and descriptions come from the schema, i.e. from developers, and
    # may contain HTML like in json-editor. Without DOMPurify, Jedison would
    # parse each of them with a DOMParser on every refresh.
    "purifyHtml": False,
    "showErrors": "change",
}


def empty_value_for_schema(schema):
    """
    Return the emptiness a schema asks for, or ``None`` if it asks for nothing.

    Used as the fallback for fields which may be left empty: ``None`` validates
    against almost no schema, and rejecting a blank field would blame whoever
    submitted the form for a value they never entered. Schemas which are fine
    with ``None`` (they allow the null type, or say so through their own
    default) keep it.

    Note that this is deliberately not used as the field's ``initial``: a
    ``startval`` of ``{}`` makes the JSON editor drop the properties it would
    otherwise offer on an empty form.
    """
    if not schema:
        return None
    if "default" in schema:
        return schema["default"]
    types = schema.get("type")
    types = types if isinstance(types, list) else [types]
    if "null" in types:
        return None
    if "object" in types:
        return {}
    if "array" in types:
        return []
    return None


class JSONEditorField(forms.JSONField):
    def __init__(self, *args, **kwargs):
        self._config = kwargs.pop("config", {})
        self._schema = kwargs.pop("schema")
        self._foreign_key_descriptions = kwargs.pop("foreign_key_descriptions", [])
        # Schemas of model fields and plugins are checked by the system checks
        if (
            kwargs.pop("warn_legacy_keys", True)
            and get_backend() == "jedison"
            and isinstance(self._schema, dict)
            and (changes := legacy_keys(self._schema))
        ):
            warnings.warn(
                "The schema uses json-editor keys which are translated at"
                f" runtime: {', '.join(map(str, changes[:5]))}"
                f"{', ...' if len(changes) > 5 else ''}",
                RuntimeWarning,
                stacklevel=2,
            )
        self._empty_value = empty_value_for_schema(self._schema)
        kwargs["widget"] = JSONEditorWidget
        super().__init__(*args, **kwargs)
        if self._config:
            self.widget.editor_config.update(self._config)
        if self._schema:
            self.widget.editor_config["schema"] = self._schema
        self.widget.foreign_key_descriptions = self._foreign_key_descriptions

    def clean(self, value):
        value = super().clean(value)

        if value is None:
            # Required fields never get here -- ``super().clean()`` has
            # already rejected them. So this is a field which may be left
            # empty, and was. That happens for real: the editor only writes
            # into the textarea once it is ready (and not at all if the tab
            # stays hidden), and for a schema without any properties that
            # write is the only thing which would ever fill it. Use the
            # schema's emptiness instead of validating ``None``, and skip
            # validation altogether if the schema is fine with ``None``.
            value = self._empty_value
            if value is None:
                return value

        if schema := self._schema:
            try:
                fastjsonschema.validate(schema, value, use_formats=False)
            except fastjsonschema.JsonSchemaValueException as ex:
                raise ValidationError(ex.message) from ex
        else:
            warnings.warn(
                "Skipping JSON validation because there's no schema.",
                RuntimeWarning,
                stacklevel=1,
            )
        return value


def resolve_foreign_key_descriptions(model, pks):
    pks = [pk for pk in pks if pk] if pks else ()
    try:
        return (
            {
                f"{model._meta.label_lower}:{obj.pk}": Truncator(obj).words(5)
                for obj in model._default_manager.filter(pk__in=pks)
            }
            if pks
            else {}
        )
    except (ValueError, TypeError):
        # This can happen when the list of primary keys contains values which
        # are not parseable as primary keys.
        return {}


class JSONEditorWidget(forms.Textarea):
    template_name = "django_json_schema_editor/widget.html"
    supported_translations = {"de"}
    jedison_languages = {"de", "en", "es", "it"}

    def __init__(self, *args, editor_config=None, **kwargs):
        self.editor_config = deepcopy(DEFAULT_CONFIG)
        if editor_config:
            self.editor_config.update(editor_config)
        super().__init__(*args, **kwargs)

    def get_editor_config(self):
        config = self.editor_config
        if "schema" in config:
            config = {**config, "schema": schema_with_lookup_urls(config["schema"])}

        if get_backend() != "jedison":
            return config

        # Ignore json-editor's defaults; everything else (``config`` passed to
        # the field) is handed to Jedison as is.
        config = {
            key: value for key, value in config.items() if key not in DEFAULT_CONFIG
        }
        if "schema" in config:
            config["schema"] = {
                "x-editJsonData": True,
                **translate_schema(config["schema"]),
            }
        language = get_language()
        return {
            **JEDISON_DEFAULT_CONFIG,
            "language": language if language in self.jedison_languages else "en",
            **config,
        }

    def get_context(self, *args, **kwargs):
        context = super().get_context(*args, **kwargs)
        context["editor_config"] = json.dumps(
            self.get_editor_config(), cls=DjangoJSONEncoder
        )

        if (fkd := getattr(self, "foreign_key_descriptions", None)) and (
            value := json.loads(context["widget"]["value"])
        ):
            fk = {}
            for model, getter in fkd:
                fk |= resolve_foreign_key_descriptions(
                    apps.get_model(model), getter(value)
                )
            context["foreign_key"] = json.dumps(fk)
        return context

    @property
    def media(self):
        if get_backend() == "jedison":
            return self._jedison_media()

        css = {
            "screen": [
                "django_json_schema_editor/vendor/material-icons.css",
                "django_json_schema_editor/django_theme.css",
            ],
        }
        js = [
            "django_json_schema_editor/vendor/jsoneditor.js",
            "django_json_schema_editor/django_theme.js",
            "django_json_schema_editor/foreign_key.js",
            "django_json_schema_editor/widget.js",
        ]
        language = get_language()
        if language in self.supported_translations:
            js.append(f"django_json_schema_editor/language_{language}.js")
        if importmap is None:
            return Media(css=css, js=js)
        js.append(Script("django_json_schema_editor/prose_editor.js", type="module"))
        return Media(importmap=importmap, css=css, js=js)

    def _jedison_media(self):
        css = {"screen": ["django_json_schema_editor/jedison/django_theme.css"]}
        js = [
            "django_json_schema_editor/vendor/jedison.umd.js",
            "django_json_schema_editor/jedison/django_theme.js",
            "django_json_schema_editor/jedison/foreign_key.js",
            "django_json_schema_editor/jedison/widget.js",
        ]
        if importmap is None:
            return Media(css=css, js=js)
        js.insert(
            -1,
            Script("django_json_schema_editor/jedison/prose_editor.js", type="module"),
        )
        # The prose editor's own CSS (and its import map)
        return prose_editor_admin_media + Media(css=css, js=js)
