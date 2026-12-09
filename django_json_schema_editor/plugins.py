import logging
from copy import deepcopy
from functools import partial

import jmespath
from content_editor.admin import ContentEditorInline
from django.apps import apps
from django.core import checks
from django.core.exceptions import ImproperlyConfigured, ValidationError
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
from django_json_schema_editor.schema import (
    foreign_key_model,
    foreign_key_paths_from_schema,
    is_foreign_key,
    normalize_path,
    schema_at_path,
    walk_foreign_keys,
)


logger = logging.getLogger(__name__)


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
            field = schema_at_path(schema, path)
            if not is_foreign_key(field):
                continue
            key = "x-options" if "x-options" in field else "options"
            options = field.setdefault(key, {})
            if isinstance(options, dict):
                options.setdefault("model", apps.get_model(model)._meta.label_lower)
    return schema


# Bases which registered foreign key references, see referencing_plugins()
_bases_with_references = []


class ReferencedObjects(dict):
    """
    Referenced objects by primary key. The keys are strings as in the JSON
    data, other keys are converted.
    """

    def __missing__(self, key):
        if isinstance(key, str):
            raise KeyError(key)
        return self[str(key)]

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default


def _objects_by_pk(model, values):
    pks = {}
    for value in values:
        try:
            pks[str(value)] = model._meta.pk.to_python(value)
        except (ValidationError, TypeError, ValueError):
            pass
    objects = model._default_manager.in_bulk(set(pks.values()))
    return ReferencedObjects(
        {key: objects[pk] for key, pk in pks.items() if pk in objects}
    )


def _model(model):
    return apps.get_model(model) if isinstance(model, str) else model


def prefetch_referenced_objects(plugins, model):
    """
    Load the objects of ``model`` (a model class or label) referenced by
    ``plugins`` with one query for ``JSONPluginBase.referenced_objects()``
    """
    model = _model(model)
    label = model._meta.label_lower
    plugins = list(plugins)
    values = {
        id(plugin): {str(value) for value in plugin._referenced_values(model)}
        for plugin in plugins
    }
    objects = _objects_by_pk(model, set().union(*values.values()))
    for plugin in plugins:
        plugin.__dict__.setdefault("_referenced_objects_cache", {})[label] = (
            ReferencedObjects(
                {key: objects[key] for key in values[id(plugin)] if key in objects}
            )
        )
    return plugins


def referencing_plugins(obj):
    """
    Return ``{base: queryset}`` with the plugins referencing ``obj`` for each
    plugin base which registered references to its model
    """
    labels = {obj._meta.label_lower, obj._meta.concrete_model._meta.label_lower}
    return {
        base: base.referencing(obj)
        for base in _bases_with_references
        if labels & set(base._foreign_key_references)
    }


_SIMPLE_PATHS_HINT = (
    "Only simple paths can be checked: names separated by dots, optionally"
    " followed by [*], [] or an index, e.g. items[*].file."
)


def check_foreign_key_paths(schema, foreign_key_paths, obj):
    """
    Return system check messages for ``foreign_key_paths`` which don't match
    the foreign key fields of ``schema``
    """
    errors = []
    fields, unsupported = walk_foreign_keys(schema)
    covered = set()
    for model, paths in foreign_key_paths.items():
        for path in paths:
            field = schema_at_path(schema, path)
            if not is_foreign_key(field):
                errors.append(
                    checks.Error(
                        f"The foreign key path {path!r} ({model}) doesn't lead"
                        " to a foreign key field in the schema.",
                        hint=_SIMPLE_PATHS_HINT,
                        obj=obj,
                        id="django_json_schema_editor.E002",
                    )
                )
                continue
            covered.add(normalize_path(path))
            if (field_model := foreign_key_model(field)) and field_model != str(
                model
            ).lower():
                errors.append(
                    checks.Error(
                        f"The foreign key field at {path!r} references"
                        f" {field_model}, but the path is listed for {model}.",
                        obj=obj,
                        id="django_json_schema_editor.E004",
                    )
                )
    for path, _field in fields:
        if path not in covered:
            errors.append(
                checks.Error(
                    f"The foreign key field at {path!r} isn't covered by"
                    " foreign_key_paths.",
                    hint="Add the path to foreign_key_paths or set the field's"
                    " model and omit foreign_key_paths to derive them.",
                    obj=obj,
                    id="django_json_schema_editor.E003",
                )
            )
    errors.extend(
        checks.Warning(
            f"The schema contains foreign key fields inside {keyword!r} at"
            f" {path!r}, which can't be checked against foreign_key_paths.",
            obj=obj,
            id="django_json_schema_editor.W002",
        )
        for path, keyword in unsupported
    )
    return errors


def check_registered_references(base):
    """
    Return system check errors for models in the ``foreign_key_paths`` of the
    proxies of ``base`` which haven't been registered with
    ``register_foreign_key_reference()``
    """
    types = {}
    for type_name, foreign_key_paths in base._proxy_types_foreign_key_paths.items():
        for model in foreign_key_paths:
            types.setdefault(model, []).append(type_name)

    registered = base.__dict__.get("_foreign_key_references", {})
    errors = []
    for model, type_names in types.items():
        try:
            label = apps.get_model(model)._meta.label_lower
        except (LookupError, ValueError):
            errors.append(
                checks.Error(
                    f"The model {model!r} in the foreign_key_paths of"
                    f" {', '.join(type_names)} doesn't exist.",
                    obj=base,
                    id="django_json_schema_editor.E006",
                )
            )
            continue
        if label not in registered:
            errors.append(
                checks.Error(
                    f"{label} is used in the foreign_key_paths of"
                    f" {', '.join(type_names)} but references to it aren't"
                    " registered.",
                    hint=f"Call {base.__name__}.register_foreign_key_reference()"
                    f" with the model {label} to protect the referenced objects"
                    " from deletion.",
                    obj=base,
                    id="django_json_schema_editor.E005",
                )
            )
    return errors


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
            paths = getattr(cls, "_proxy_types_foreign_key_paths", {})
            if (type_name := cls.__dict__.get("TYPE")) in paths:
                errors.extend(
                    check_foreign_key_paths(cls.SCHEMA, paths[type_name], cls)
                )
        if "_proxy_types_foreign_key_paths" in cls.__dict__:
            errors.extend(check_registered_references(cls))
        return errors

    @classmethod
    def get_queryset(cls):
        return super().get_queryset().downcast()

    @classmethod
    def proxy_types(cls):
        """
        Return the registered proxies as ``{type: proxy class}``
        """
        return dict(getattr(cls, "_proxy_types_map", {}))

    @classmethod
    def proxy_for_type(cls, type_name):
        """
        Return the proxy class of ``type_name``, raises ``KeyError`` for
        unknown types
        """
        return cls._proxy_types_map[type_name]

    @classmethod
    def foreign_key_paths_for_type(cls, type_name):
        """
        Return the foreign key paths of ``type_name`` as ``{model: [paths]}``,
        raises ``KeyError`` for unknown types
        """
        return deepcopy(cls._proxy_types_foreign_key_paths[type_name])

    @classmethod
    def referencing(cls, obj):
        """
        Return a queryset of the plugins referencing ``obj``, only those of
        this type when called on a proxy. The model of ``obj`` must have been
        registered with ``register_foreign_key_reference()``.
        """
        references = getattr(cls, "_foreign_key_references", {})
        for label in (
            obj._meta.label_lower,
            obj._meta.concrete_model._meta.label_lower,
        ):
            if name := references.get(label):
                break
        else:
            raise ValueError(
                f"References to {obj._meta.label_lower} haven't been registered"
                f" on {cls.__name__}."
            )
        queryset = cls.objects.filter(**{name: obj})
        if type_name := cls.__dict__.get("TYPE"):
            queryset = queryset.filter(type=type_name)
        return queryset

    def _referenced_values(self, model):
        paths = getattr(self, "_proxy_types_foreign_key_paths", {}).get(self.type, {})
        if not (paths := paths.get(model._meta.label_lower)):
            return []
        return paths_to_pks(self.data, to=model, paths=paths)

    def referenced_objects(self, model):
        """
        Return the objects of ``model`` (a model class or label) referenced in
        the data as a dict keyed by the primary keys as strings. Cached on the
        instance; use ``prefetch_referenced_objects()`` for many plugins.
        """
        model = _model(model)
        cache = self.__dict__.setdefault("_referenced_objects_cache", {})
        label = model._meta.label_lower
        if label not in cache:
            cache[label] = _objects_by_pk(model, self._referenced_values(model))
        return cache[label]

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
        cls._proxy_types_foreign_key_paths[type_name] = (
            foreign_key_paths_from_schema(schema)
            if foreign_key_paths is None
            else {model.lower(): paths for model, paths in foreign_key_paths.items()}
        )
        _inject_into_module(new_type)
        return new_type

    @classmethod
    def register_foreign_key_reference(cls, model, *, name):
        if "_foreign_key_references" not in cls.__dict__:
            cls._foreign_key_references = {}
        cls._foreign_key_references[model._meta.label_lower] = name
        if cls not in _bases_with_references:
            _bases_with_references.append(cls)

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
                warn_legacy_keys=False,
            )
        return super().formfield_for_dbfield(db_field, request, **kwargs)
