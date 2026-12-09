from django_json_schema_editor.fields import JSONField


class JSONSchemaAdminMixin:
    """
    Use the schemas of the admin's model, e.g. of a proxy, for ``JSONField``
    with per-class schemas
    """

    def formfield_for_dbfield(self, db_field, request, **kwargs):
        if isinstance(db_field, JSONField):
            kwargs.setdefault("model", self.model)
        return super().formfield_for_dbfield(db_field, request, **kwargs)
