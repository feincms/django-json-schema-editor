import logging
import re
from copy import deepcopy
from functools import partial

import jmespath
from content_editor.admin import ContentEditorInline
from django.apps import apps
from django.core.exceptions import ImproperlyConfigured
from django.db import models
from django.db.models.query import ModelIterable
from django.utils.text import capfirst
from django.utils.translation import gettext_lazy as _

from django_json_schema_editor.fields import (
    JSONField,
    _inject_into_module,
    paths_to_pks,
)
from django_json_schema_editor.forms import JSONEditorField
from django_json_schema_editor.jedison import check_schema


logger = logging.getLogger(__name__)


# A segment of a simple JMESPath expression: a name followed by any number of
# indexes, wildcards or flattens, e.g. ``items[*]``, ``rows[0][*]`` or ``files[]``
_SEGMENT = re.compile(
    r"^(?P<name>[A-Za-z_][A-Za-z0-9_]*)(?P<indexes>(\[(\*|\d+)?\])*)$"
)


def _schema_at_path(schema, path):
    """
    Return the subschema a simple JMESPath expression points to, or ``None``
    if the expression isn't simple or the schema doesn't contain it
    """
    for segment in path.split("."):
        if not (match := _SEGMENT.match(segment)):
            return None
        schema = schema.get("properties", {}).get(match["name"])
        for _index in range(match["indexes"].count("[")):
            if not isinstance(schema, dict):
                return None
            schema = schema.get("items")
        if not isinstance(schema, dict):
            return None
    return schema


def schema_with_foreign_key_models(schema, foreign_key_paths):
    """
    Return a copy of ``schema`` where foreign key fields found by
    ``foreign_key_paths`` know their model, which is needed to show the
    description of the referenced object next to the ID. Models set in the
    schema are kept.
    """
    schema = deepcopy(schema)
    for model, paths in foreign_key_paths.items():
        for path in paths:
            field = _schema_at_path(schema, path)
            if not field or field.get("format") != "foreign_key":
                continue
            key = "x-options" if "x-options" in field else "options"
            options = field.setdefault(key, {})
            if isinstance(options, dict):
                options.setdefault("model", apps.get_model(model)._meta.label_lower)
    return schema


class _LenientJSONPluginModelIterable(ModelIterable):
    def __iter__(self):
        mapping = self.queryset.model._proxy_types_map
        for obj in super().__iter__():
            if cls := mapping.get(obj.type):
                obj.__class__ = cls
                yield obj
            else:
                logger.error(
                    "Skipping %r with unknown proxy type %r (pk=%s)",
                    obj.__class__,
                    obj.type,
                    obj.pk,
                )


class _StrictJSONPluginModelIterable(ModelIterable):
    def __iter__(self):
        mapping = self.queryset.model._proxy_types_map
        for obj in super().__iter__():
            obj.__class__ = mapping[obj.type]
            yield obj


class _JSONPluginQuerySet(models.QuerySet):
    def downcast(self, *, strict=True):
        obj = self._chain()
        obj._iterable_class = (
            _StrictJSONPluginModelIterable
            if strict
            else _LenientJSONPluginModelIterable
        )
        return obj


class JSONPluginBase(models.Model):
    type = models.CharField(_("type"), max_length=1000, editable=False)
    data = JSONField("", blank=True)

    objects = _JSONPluginQuerySet.as_manager()

    class Meta:
        abstract = True

    def __str__(self):
        path_value = None
        schema = getattr(self, "SCHEMA", {})
        if schema and (path := schema.get("__str__")):
            try:
                path_value = jmespath.search(path, self.data)
            except Exception:
                pass

        if path_value:
            return str(path_value)
        if title := schema.get("title"):
            return str(title)

        type = self.type
        if cls := self._proxy_types_map.get(self.type):
            type = cls._meta.verbose_name
        return f'{capfirst(type)} on {self.parent._meta.verbose_name} "{self.parent}"'

    def save(self, *args, **kwargs):
        self.type = self.TYPE
        super().save(*args, **kwargs)

    save.alters_data = True

    @classmethod
    def check(cls, **kwargs):
        errors = super().check(**kwargs)
        # Only check proxies' own schemas, not the one inherited by a subclass
        if "SCHEMA" in cls.__dict__:
            errors.extend(check_schema(cls.SCHEMA, cls, "SCHEMA"))
        return errors

    @classmethod
    def get_queryset(cls):
        return super().get_queryset().downcast()

    @classmethod
    def proxy(
        cls,
        type_name,
        *,
        schema,
        foreign_key_paths=None,
        verbose_name=None,
        meta=None,
        mixins=None,
    ):
        meta = {} if meta is None else meta
        meta["proxy"] = True
        meta["app_label"] = cls._meta.app_label
        meta.setdefault("verbose_name", verbose_name or type_name)

        meta_class = type("Meta", (cls.Meta,), meta)

        if not hasattr(cls, "_proxy_types_map"):
            cls._proxy_types_map = {}
            cls._proxy_types_foreign_key_paths = {}

        if type_name in cls._proxy_types_map:
            raise ImproperlyConfigured(
                f"The proxy type {type_name!r} has already been registered on {cls!r}."
            )

        # Convert mixins to tuple if provided as list
        mixins_tuple = tuple(mixins) if mixins else ()

        new_type_name = f"{cls.__qualname__}_{type_name}"
        new_type = type(
            new_type_name,
            (*mixins_tuple, cls),
            {
                "__module__": cls.__module__,
                "Meta": meta_class,
                "TYPE": type_name,
                "SCHEMA": schema,
            },
        )
        cls._proxy_types_map[type_name] = new_type
        cls._proxy_types_foreign_key_paths[type_name] = foreign_key_paths or {}
        _inject_into_module(new_type)
        return new_type

    @classmethod
    def register_foreign_key_reference(cls, model, *, name):
        def _getter(plugin):
            if (
                foreign_key_paths := cls._proxy_types_foreign_key_paths.get(plugin.type)
            ) and (paths := foreign_key_paths.get(model._meta.label_lower)):
                return paths_to_pks(
                    to=model,
                    paths=paths,
                    data=plugin.data,
                )
            return []

        cls.register_data_reference(model, name=name, getter=_getter)


class JSONPluginInline(ContentEditorInline):
    def get_queryset(self, request):
        return super().get_queryset(request).filter(type=self.model.TYPE)

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if db_field.name == "data":
            foreign_key_paths = self.model._proxy_types_foreign_key_paths.get(
                self.model.TYPE, {}
            )
            foreign_key_descriptions = getattr(self, "foreign_key_descriptions", [])
            if not foreign_key_descriptions:
                for model, paths in foreign_key_paths.items():
                    to = apps.get_model(model)
                    foreign_key_descriptions.append(
                        (
                            to._meta.label_lower,
                            partial(paths_to_pks, to=to, paths=paths),
                        )
                    )
            kwargs["form_class"] = partial(
                JSONEditorField,
                schema=schema_with_foreign_key_models(
                    self.model.SCHEMA, foreign_key_paths
                ),
                foreign_key_descriptions=foreign_key_descriptions,
            )
        return super().formfield_for_dbfield(db_field, request, **kwargs)
