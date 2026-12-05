"""
Translation of json-editor schema keys into their Jedison equivalents

json-editor reads its UI options from ``format`` and ``options``, Jedison from
``x-`` keys and ``x-options``. ``translate_schema()`` converts schemas written
for json-editor so that they keep working, ``legacy_keys()`` lists what it
changed for the system check.
"""

import itertools

from django.conf import settings
from django.core import checks


def get_backend():
    """
    The editor to use, ``"jsoneditor"`` (default) or ``"jedison"``
    """
    return getattr(settings, "JSON_SCHEMA_EDITOR_BACKEND", "jsoneditor")


# Formats which only choose a widget in json-editor. They're replaced by
# ``x-format``; ``format`` is removed because they aren't validation formats.
_WIDGET_FORMATS = {
    ("array", "tabs"): "nav-vertical",
    ("array", "tabs-top"): "nav-horizontal",
    ("object", "grid"): "grid",
    ("object", "grid-strict"): "grid",
    ("boolean", "checkbox"): "checkbox",
    ("string", "textarea"): "textarea",
    ("string", "radio"): "radios",
    ("number", "radio"): "radios",
    ("integer", "radio"): "radios",
}

# Formats which are validation formats as well as input types. They stay and
# additionally choose the input type.
_INPUT_FORMATS = {
    "color",
    "date",
    "datetime-local",
    "email",
    "month",
    "password",
    "tel",
    "time",
    "url",
    "week",
}

# json-editor option -> Jedison option (inside ``x-options``)
_RENAMED_OPTIONS = {
    "enum_titles": "enumTitles",
    "grid_columns": "gridColumns",
}

# Keys whose values are (maps or lists of) subschemas
_SUBSCHEMA_MAPS = {
    "properties",
    "patternProperties",
    "$defs",
    "definitions",
    "dependentSchemas",
}
_SUBSCHEMA_LISTS = {"allOf", "anyOf", "oneOf", "prefixItems"}
_SUBSCHEMAS = {
    "items",
    "additionalItems",
    "additionalProperties",
    "contains",
    "not",
    "if",
    "then",
    "else",
    "propertyNames",
    "unevaluatedItems",
    "unevaluatedProperties",
}


class Change:
    """One json-editor key found in a schema"""

    def __init__(self, path, old, new=None):
        self.path = path
        self.old = old
        self.new = new

    def __str__(self):
        if self.new is None:
            return f"{self.path}: {self.old} has no effect, remove it"
        return f"{self.path}: {self.old} -> {self.new}"

    def __repr__(self):
        return f"<Change {self}>"


def _types(schema):
    types = schema.get("type")
    return set(types) if isinstance(types, list) else {types}


def _items_are_objects(schema):
    items = schema.get("items")
    return isinstance(items, dict) and "object" in _types(items)


def _join(path, key):
    return f"{path}.{key}" if path else str(key)


def _translate_format(schema, value, here, changes):
    """
    Return the translation of a ``format`` as a dict of keys
    """
    types = _types(schema)
    new = None
    if "array" in types and value == "checkbox":
        # Jedison uses checkboxes for arrays of unique enum values anyway
        changes.append(Change(here, '"format": "checkbox"'))
        return {}
    if "array" in types and value == "table":
        new = "table-object" if _items_are_objects(schema) else "table"
    else:
        new = next(
            (
                new
                for (type, old), new in _WIDGET_FORMATS.items()
                if old == value and type in types
            ),
            None,
        )
    if new:
        changes.append(Change(here, f'"format": "{value}"', f'"x-format": "{new}"'))
        return {"x-format": new}
    if value in _INPUT_FORMATS and "x-format" not in schema:
        return {"format": value, "x-format": value}
    return {"format": value}


def _translate_options(options, here, changes):
    """
    Return the translation of json-editor ``options`` (for ``x-options``)
    """
    result = {}
    moved = False
    for option, value in options.items():
        if option == "grid_break":
            changes.append(
                Change(
                    here,
                    '"options": {"grid_break": ...}',
                    '"x-options": {"grid": {"newRow": true}} on the next property',
                )
            )
            continue
        if new_option := _RENAMED_OPTIONS.get(option):
            changes.append(
                Change(
                    here,
                    f'"options": {{"{option}": ...}}',
                    f'"x-options": {{"{new_option}": ...}}',
                )
            )
        else:
            new_option = option
            moved = True
        if new_option == "gridColumns" and isinstance(value, str):
            try:
                result[new_option] = int(value)
                continue
            except ValueError:
                pass
        result[new_option] = value
    if moved:
        changes.append(Change(here, '"options"', '"x-options"'))
    return result


def _translate_subschemas(key, value, path, changes):
    if isinstance(value, list):
        return [
            _translate(sub, _join(path, f"{key}[{i}]"), changes)
            for i, sub in enumerate(value)
        ]
    if key in _SUBSCHEMA_MAPS and isinstance(value, dict):
        return {
            name: _translate(sub, _join(path, f"{key}.{name}"), changes)
            for name, sub in value.items()
        }
    return _translate(value, _join(path, key), changes)


def _translate(schema, path, changes):
    if not isinstance(schema, dict):
        return schema

    result = {}
    x_options = {}
    here = path or "(root)"

    for key, value in schema.items():
        if key == "format" and isinstance(value, str):
            result |= _translate_format(schema, value, here, changes)
        elif key == "propertyOrder":
            result["x-propertyOrder"] = value
            changes.append(Change(here, '"propertyOrder"', '"x-propertyOrder"'))
        elif key == "headerTemplate":
            changes.append(Change(here, '"headerTemplate"'))
        elif key == "options" and isinstance(value, dict):
            x_options = _translate_options(value, here, changes)
        elif key in _SUBSCHEMA_MAPS | _SUBSCHEMA_LISTS | _SUBSCHEMAS:
            result[key] = _translate_subschemas(key, value, path, changes)
        else:
            result[key] = value

    if x_options:
        result["x-options"] = {**x_options, **schema.get("x-options", {})}

    if isinstance(schema.get("properties"), dict):
        _translate_grid_breaks(schema["properties"], result["properties"])

    # json-editor infers the type, Jedison offers a choice of all types
    # (and drops the value when another one is chosen)
    if "type" not in schema and (type := _inferred_type(schema)):
        result = {"type": type, **result}
        changes.append(Change(here, 'no "type"', f'"type": "{type}"'))

    return result


def _inferred_type(schema):
    if any(key in schema for key in ("properties", "patternProperties")):
        return "object"
    if any(key in schema for key in ("items", "prefixItems")):
        return "array"
    return None


def _property_order(item):
    _name, schema = item
    order = schema.get("propertyOrder", 1000) if isinstance(schema, dict) else 1000
    return order if isinstance(order, (int, float)) else 1000


def _translate_grid_breaks(properties, translated):
    """
    json-editor's ``grid_break`` ends the row after a property, Jedison's
    ``newRow`` starts a new row before one
    """
    ordered = [
        name for name, _schema in sorted(properties.items(), key=_property_order)
    ]
    for name, following in itertools.pairwise(ordered):
        options = (
            properties[name].get("options")
            if isinstance(properties[name], dict)
            else None
        )
        if isinstance(options, dict) and options.get("grid_break"):
            schema = translated[following] = dict(translated[following])
            x_options = schema["x-options"] = dict(schema.get("x-options", {}))
            x_options["grid"] = {**x_options.get("grid", {}), "newRow": True}


def translate_schema(schema):
    """
    Return a copy of ``schema`` with json-editor keys replaced by their Jedison
    equivalents. Schemas which already use Jedison's keys stay as they are.
    """
    return _translate(schema, "", [])


def legacy_keys(schema):
    """
    Return the json-editor keys found in ``schema`` as a list of ``Change``
    """
    changes = []
    _translate(schema, "", changes)
    return changes


MAX_HINT_LINES = 20


def check_schema(schema, obj, label):
    """
    Return a list with a system check warning if ``schema`` uses json-editor
    keys, or an empty list
    """
    if get_backend() != "jedison" or not isinstance(schema, dict):
        return []
    if not (changes := legacy_keys(schema)):
        return []

    lines = [str(change) for change in changes[:MAX_HINT_LINES]]
    if len(changes) > MAX_HINT_LINES:
        lines.append(f"... ({len(changes) - MAX_HINT_LINES} more)")
    lines.append(
        "See https://django-json-schema-editor.readthedocs.io/"
        "#migrating-schemas-from-json-editor"
    )
    return [
        checks.Warning(
            f"{label} uses json-editor keys which are translated at runtime.",
            hint="\n".join(lines),
            obj=obj,
            id="django_json_schema_editor.W001",
        )
    ]
