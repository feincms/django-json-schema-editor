"""
Helpers for foreign key fields in schemas
"""

import re
from urllib.parse import urlencode

from django.apps import apps
from django.urls import NoReverseMatch, reverse
from django.utils.functional import lazy

from django_json_schema_editor.jedison import (
    _SUBSCHEMA_LISTS,
    _SUBSCHEMA_MAPS,
    _SUBSCHEMAS,
    get_backend,
)


_IDENTIFIER = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")

# A segment of a simple JMESPath expression: a name followed by any number of
# indexes, wildcards or flattens, e.g. ``items[*]``, ``rows[0][*]`` or ``files[]``
_SEGMENT = re.compile(
    r"^(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?P<indexes>(\[(\*|\d+)?\])*)$"
)


def is_foreign_key(schema):
    return isinstance(schema, dict) and schema.get("format") == "foreign_key"


def foreign_key_options(schema):
    """
    Return the options dict of a foreign key field (``x-options`` if it has
    them, ``options`` otherwise), or an empty dict
    """
    options = schema.get("x-options" if "x-options" in schema else "options")
    return options if isinstance(options, dict) else {}


def foreign_key_model(schema):
    """
    Return the lowercased ``model`` option of a foreign key field, or ``None``
    """
    model = foreign_key_options(schema).get("model")
    return str(model).lower() if model else None


def _contains_foreign_key(value):
    if is_foreign_key(value):
        return True
    if isinstance(value, dict):
        return any(_contains_foreign_key(v) for v in value.values())
    if isinstance(value, list):
        return any(_contains_foreign_key(v) for v in value)
    return False


def _join(path, name):
    return f"{path}.{name}" if path else name


def walk_foreign_keys(schema):
    """
    Return the foreign key fields of ``schema`` as a list of ``(path, field)``
    where ``path`` is a simple JMESPath expression (e.g. ``items[*].file``),
    and the places where foreign key fields can't be followed (``anyOf``,
    ``$defs``, ``patternProperties``, property names which aren't identifiers,
    ...) as a list of ``(path, keyword)``
    """
    fields = []
    unsupported = []

    def walk(schema, path):
        if not isinstance(schema, dict):
            return
        if is_foreign_key(schema):
            fields.append((path, schema))
        for key, value in schema.items():
            if key == "properties" and isinstance(value, dict):
                for name, subschema in value.items():
                    if _IDENTIFIER.match(name):
                        walk(subschema, _join(path, name))
                    elif _contains_foreign_key(subschema):
                        unsupported.append((path or "(root)", f"properties.{name}"))
            elif key == "items" and isinstance(value, dict) and path:
                walk(value, f"{path}[*]")
            elif (
                key in _SUBSCHEMA_MAPS | _SUBSCHEMA_LISTS | _SUBSCHEMAS
                and _contains_foreign_key(value)
            ):
                unsupported.append((path or "(root)", key))

    walk(schema, "")
    return fields, unsupported


def normalize_path(path):
    """
    Treat ``[*]``, ``[]`` and indexes alike
    """
    return re.sub(r"\[(\*|\d+)?\]", "[*]", path)


def schema_at_path(schema, path):
    """
    Return the subschema a simple JMESPath expression points to, or ``None``
    if the expression isn't simple or the schema doesn't contain it
    """
    for segment in path.split("."):
        if not (match := _SEGMENT.match(segment)):
            return None
        if not isinstance(schema.get("properties"), dict):
            return None
        schema = schema["properties"].get(match["name"])
        for _index in range(match["indexes"].count("[")):
            if not isinstance(schema, dict):
                return None
            schema = schema.get("items")
        if not isinstance(schema, dict):
            return None
    return schema


def foreign_key_paths_from_schema(schema):
    """
    Return ``{model: [paths]}`` for the foreign key fields of ``schema`` which
    name their model
    """
    paths = {}
    fields, _unsupported = walk_foreign_keys(schema)
    for path, field in fields:
        if model := foreign_key_model(field):
            paths.setdefault(model, []).append(path)
    return paths


def _model_label(model):
    return model.lower() if isinstance(model, str) else model._meta.label_lower


def admin_lookup_url(model, limit_choices_to=None):
    """
    Return the URL of the admin changelist of ``model`` (a model class or
    label) opened as a lookup popup returning the primary key, filtered by
    ``limit_choices_to`` (a dict of lookups, or a callable returning one, like
    ``ForeignKey.limit_choices_to``) like the admin's raw ID widget
    """
    from django.contrib.admin.widgets import url_params_from_lookup_dict  # noqa: PLC0415

    if isinstance(model, str):
        model = apps.get_model(model)
    opts = model._meta
    url = reverse(f"admin:{opts.app_label}_{opts.model_name}_changelist")
    query = {"_popup": 1, "_to_field": opts.pk.attname}
    if callable(limit_choices_to):
        limit_choices_to = limit_choices_to()
    if limit_choices_to:
        query |= url_params_from_lookup_dict(limit_choices_to)
    return f"{url}?{urlencode(query)}"


_lazy_admin_lookup_url = lazy(admin_lookup_url, str)


def foreign_key_field(model, *, title=None, limit_choices_to=None):
    """
    Return the schema of a foreign key field referencing ``model`` (a model
    class or label) with a lookup in the admin changelist, filtered by
    ``limit_choices_to``. The URL is reversed lazily.
    """
    options = {
        "url": _lazy_admin_lookup_url(_model_label(model), limit_choices_to),
        "model": _model_label(model),
    }
    field = {"type": "string", "format": "foreign_key"}
    if title is not None:
        field["title"] = title
    field["x-options" if get_backend() == "jedison" else "options"] = options
    return field


def schema_with_lookup_urls(schema):
    """
    Return ``schema`` with the admin lookup URL added to foreign key fields
    which name their ``model`` but have no ``url``. Only the parts of the
    schema which change are copied.
    """
    if isinstance(schema, list):
        result = [schema_with_lookup_urls(item) for item in schema]
        return result if any(a is not b for a, b in zip(result, schema)) else schema
    if not isinstance(schema, dict):
        return schema

    result = {key: schema_with_lookup_urls(value) for key, value in schema.items()}
    changed = any(result[key] is not schema[key] for key in schema)

    if is_foreign_key(schema):
        key = "x-options" if "x-options" in schema else "options"
        options = foreign_key_options(schema)
        if (model := options.get("model")) and not options.get("url"):
            try:
                url = admin_lookup_url(model)
            except (LookupError, ValueError, NoReverseMatch):
                pass
            else:
                result[key] = {**options, "url": url}
                changed = True

    return result if changed else schema
