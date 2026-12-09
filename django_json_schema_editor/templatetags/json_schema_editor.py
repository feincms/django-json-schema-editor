from django import template


register = template.Library()


@register.filter
def referenced_objects(plugin, model):
    """
    ``{% with files=plugin|referenced_objects:"files.file" %}``
    """
    return plugin.referenced_objects(model)


@register.filter
def lookup(mapping, key):
    """
    ``{{ files|lookup:item.file }}``
    """
    return mapping.get(key) if mapping else None
