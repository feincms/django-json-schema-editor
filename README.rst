Django JSON Schema Editor
=========================

A powerful Django widget for integrating `@json-editor/json-editor <https://www.npmjs.com/package/@json-editor/json-editor>`_ with Django forms and admin interfaces. It provides a rich, schema-based editing experience for JSON data in Django applications.

See `the blog post for the announcement and a screenshot <https://406.ch/writing/django-json-schema-editor/>`_.

Features
--------

- Schema-based validation for JSON data
- Django admin integration
- Rich text editing capabilities with optional prose editor
- Foreign key references with Django admin lookups
- Referential integrity for JSON data containing model references

JSON Schema Support
-------------------

The widget supports the `JSON Schema <https://json-schema.org/>`_ standard for defining the structure and validation rules of your JSON data. Notable supported features include:

- Basic types: string, number, integer, boolean, array, object
- Format validations: date, time, email, etc.
- Custom formats: prose (rich text), foreign_key (model references)
- Required properties
- Enums and default values
- Nested objects and arrays

The `documentation for the json-editor <https://www.npmjs.com/package/@json-editor/json-editor>`_ offers a good overview over all supported features.

Installation
------------

.. code-block:: bash

   pip install django-json-schema-editor

For django-prose-editor support (rich text editing):

.. code-block:: bash

   pip install django-json-schema-editor[prose]

Usage
-----

Basic Setup
~~~~~~~~~~~

1. Add ``django_json_schema_editor`` to your ``INSTALLED_APPS``:

   .. code-block:: python

      INSTALLED_APPS = [
          # ...
          'django_json_schema_editor',
          # ...
      ]

2. Use the ``JSONField`` in your models:

   .. code-block:: python

      from django.db import models
      from django_json_schema_editor.fields import JSONField

      class MyModel(models.Model):
          data = JSONField(
              schema={
                  "type": "object",
                  "properties": {
                      "title": {"type": "string"},
                      "description": {"type": "string"},
                      "count": {"type": "integer"},
                  },
                  "required": ["title", "description", "count"],
              }
          )

**Note!** ``required`` contains a list of properties which should exist in the
JSON blob. The values themselves do not have to be truthy. The advantage of
always specifying ``required`` is that the properties are automatically shown
also when editing data which was added when those properties didn't all exist
yet.

Per-Class Schemas
^^^^^^^^^^^^^^^^^

``schema`` may also be the name of an attribute of the model class or a
callable receiving the model class. This allows proxies (or subclasses) to
have their own schema for the same field:

.. code-block:: python

   class Preferences(models.Model):
       SETTINGS_SCHEMA = {"type": "object", "properties": {...}}

       settings = JSONField(schema="SETTINGS_SCHEMA")

   class NewsletterPreferences(Preferences):
       SETTINGS_SCHEMA = {"type": "object", "properties": {...}}

       class Meta:
           proxy = True

The system checks run for the schema of every class defining it.
``field.get_schema(model)`` returns the schema of a class and
``field.formfield(model=...)`` uses it. Django passes the model of the field
to ``formfield()``, i.e. the concrete model, so admins of proxies need the
``JSONSchemaAdminMixin``:

.. code-block:: python

   from django_json_schema_editor.admin import JSONSchemaAdminMixin

   @admin.register(NewsletterPreferences)
   class NewsletterPreferencesAdmin(JSONSchemaAdminMixin, admin.ModelAdmin):
       pass

Rich Text Editing
~~~~~~~~~~~~~~~~~

For rich text editing, use the ``prose`` format:

.. code-block:: python

   class MyModel(models.Model):
       data = JSONField(
           schema={
               "type": "object",
               "properties": {
                   "title": {"type": "string"},
                   "content": {"type": "string", "format": "prose"},
               },
               "required": ["title", "content"],
           }
       )

Configuring Prose Editor Extensions
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

You can customize which formatting options are available in the prose editor by
specifying extensions in the field options:

.. code-block:: python

   class MyModel(models.Model):
       data = JSONField(
           schema={
               "type": "object",
               "properties": {
                   "title": {"type": "string"},
                   "content": {
                       "type": "string",
                       "format": "prose",
                       "options": {
                           "extensions": {
                               "Bold": True,
                               "Italic": True,
                               # Only Bold and Italic will be available
                               # (core extensions are always included)
                           }
                       }
                   },
               },
               "required": ["title", "content"],
           }
       )

The prose editor always includes core extensions (Document, Paragraph,
HardBreak, Text, Menu). By default, it also includes Bold, Italic, Underline,
Subscript, and Superscript extensions. When you specify custom extensions, only
the core extensions plus your specified extensions will be active.

Foreign Key References
~~~~~~~~~~~~~~~~~~~~~~

You can reference Django models in your JSON data:

.. code-block:: python

   class MyModel(models.Model):
       data = JSONField(
           schema={
               "type": "object",
               "properties": {
                   "title": {"type": "string"},
                   "image": {
                       "type": "string",
                       "format": "foreign_key",
                       "options": {
                           "url": "/admin/myapp/image/?_popup=1&_to_field=id",
                           "model": "myapp.image",
                       },
                   },
               },
               "required": ["title", "image"],
           }
       )

The ``options`` of a ``foreign_key`` field:

- ``url``: The admin changelist opened by the lookup button. ``_popup=1``
  opens it as a popup, ``_to_field=id`` makes it return the primary key.
- ``model``: The model label (``"app_label.model_name"``, lowercase). It's
  used to show the label of the referenced object next to the primary key,
  see below. Without it only the primary key is shown.

When ``url`` is missing, the widget uses the changelist of ``model`` in the
default admin site (``admin:<app_label>_<model_name>_changelist``), with
``_popup=1`` and ``_to_field`` set to the primary key.

``foreign_key_field()`` returns the schema of a foreign key field.
``limit_choices_to`` filters the changelist like the same argument of
``ForeignKey`` does in the admin's raw ID widget (a dict of lookups or a
callable returning one). The URL is reversed lazily, so the helper can be used
where models are defined:

.. code-block:: python

   from django_json_schema_editor.schema import foreign_key_field

   schema = {
       "type": "object",
       "properties": {
           "image": foreign_key_field("myapp.image", title="Image"),
           "pdf": foreign_key_field(
               "files.file", limit_choices_to={"type": "pdf"}
           ),
       },
   }

Displaying Foreign Key Labels
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

By default, foreign key fields only store the primary key value. To display human-readable labels in the admin interface, use the ``foreign_key_descriptions`` parameter:

.. code-block:: python

   class Article(models.Model):
       data = JSONField(
           schema={
               "type": "object",
               "properties": {
                   "title": {"type": "string"},
                   "featured_image": {
                       "type": "string",
                       "format": "foreign_key",
                       "options": {
                           "url": "/admin/myapp/image/?_popup=1&_to_field=id",
                           "model": "myapp.image",
                       },
                   },
                   "gallery": {
                       "type": "array",
                       "items": {
                           "type": "string",
                           "format": "foreign_key",
                           "options": {
                               "url": "/admin/myapp/image/?_popup=1&_to_field=id",
                               "model": "myapp.image",
                           },
                       },
                   },
               },
               "required": ["title"],
           },
           foreign_key_descriptions=[
               ("myapp.image", lambda data: [
                   pk for pk in [data.get("featured_image")] + data.get("gallery", []) if pk
               ]),
           ],
       )

The ``foreign_key_descriptions`` parameter accepts a list of tuples, where each tuple contains:

1. **Model label** (string): The model's app label and model name in the format ``"app_label.model_name"``
2. **Getter function**: A callable that takes the JSON data and returns a **list** of primary keys to resolve

**Important**: The getter function must always return a list of primary keys (even for single foreign key values), which will be resolved to display strings in the admin interface.

The labels are matched to the fields by their ``model`` option, so it has to
be set on each foreign key field and be the same label as in
``foreign_key_descriptions``. The model of the admin changelist in ``url``
doesn't count: a lookup in the admin of a proxy model still needs the label
of the model in ``foreign_key_descriptions``.

Data References and Referential Integrity
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

One of the most powerful features is the ability to maintain referential integrity between JSON data and model instances. This prevents referenced objects from being deleted while they're still in use.

Basic Usage with JSONField
^^^^^^^^^^^^^^^^^^^^^^^^^^

For regular Django models using ``JSONField``, you can manually register data references:

.. code-block:: python

   from django.db import models
   from django_json_schema_editor.fields import JSONField

   class Image(models.Model):
       title = models.CharField(max_length=100)
       file = models.FileField(upload_to='images/')

   class Article(models.Model):
       data = JSONField(
           schema={
               "type": "object",
               "properties": {
                   "title": {"type": "string"},
                   "content": {"type": "string", "format": "prose"},
                   "featured_image": {
                       "type": "string",
                       "format": "foreign_key",
                       "options": {
                           "url": "/admin/myapp/image/?_popup=1&_to_field=id",
                       },
                   },
               },
               "required": ["title", "content", "featured_image"],
           }
       )

   def get_image_ids(article):
       if image_id := article.data.get("featured_image"):
           return [int(image_id)]
       return []

   # Register the reference to prevent images from being deleted when they're referenced
   Article.register_data_reference(
       Image,
       name="featured_images",
       getter=get_image_ids,
   )

This prevents a referenced image from being deleted as long as it's referenced in an article's JSON data.

The ``name`` field will be the name of the underlying ``ManyToManyField`` which actually references the ``Image`` instances.

**Important**: The ``get_image_ids`` getter must be written defensively -- you cannot assume the model is valid. For example, you cannot assume that foreign key values are set (even when they are ``null=False``). Django's validation hasn't cleared the model before the getter is invoked for the first time.

You can use the ``paths_to_pks`` utility also; the ``get_image_ids`` implementation using it would look like this:

.. code-block:: python

   from django_json_schema_editor.fields import paths_to_pks

   def get_image_ids(article):
       return paths_to_pks(to=Image, paths=["featured_image"], data=article.data)

Streamlined Approach with foreign_key_paths
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

For JSON plugins (see the feincms3 section below), the ``foreign_key_paths`` parameter provides a more declarative way to achieve the same result without writing manual getter functions. Instead of extracting values with custom Python code, you specify JMESPath expressions that locate foreign keys in your JSON structure.

feincms3 JSON Plugin Support
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

Django JSON Schema Editor provides enhanced support for feincms3 JSON plugins with self-describing capabilities using jmespath values. This allows for more intelligent display names and better integration with feincms3's plugin system.

Self-Describing JSON Plugins
^^^^^^^^^^^^^^^^^^^^^^^^^^^^

When using the ``jmespath`` dependency, you can define schemas that describe how to extract display values from the JSON data:

.. code-block:: python

   from django_json_schema_editor.plugins import JSONPluginBase

   class TextPlugin(JSONPluginBase):
       SCHEMA = {
           "type": "object",
           "title": "Text Block",
           "__str__": "title",  # jmespath to extract display value
           "properties": {
               "title": {
                   "type": "string",
                   "title": "Title",
               },
               "content": {
                   "type": "string",
                   "format": "prose",
                   "title": "Content",
               },
           },
           "required": ["title", "content"],
       }

With this setup:

1. **Display Names**: The ``__str__`` method will use the jmespath (``title``) to extract a display value from the plugin's data
2. **Fallback Behavior**: If the jmespath fails or the value is empty, it falls back to the schema's ``title`` field
3. **Default Fallback**: As a last resort, it falls back to the standard plugin type name

This feature makes feincms3 plugin instances much more readable in the admin interface and throughout your application.

Foreign Key References in JSON Plugins
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

When your JSON plugins contain foreign key references, you can use ``foreign_key_paths`` to streamline the configuration:

.. code-block:: python

   from django_json_schema_editor.plugins import JSONPluginBase

   class VocabularyPlugin(JSONPluginBase):
       SCHEMA = {
           "type": "object",
           "title": "Vocabulary Table",
           "__str__": "title",
           "properties": {
               "title": {"type": "string"},
               "items": {
                   "type": "array",
                   "items": {
                       "type": "object",
                       "properties": {
                           "word": {"type": "string"},
                           "audiofile": {
                               "type": "string",
                               "format": "foreign_key",
                               "options": {
                                   "url": "/admin/files/file/?_popup=1&_to_field=id",
                                   "model": "files.file",
                               },
                           },
                           "example": {"type": "string"},
                           "example_audiofile": {
                               "type": "string",
                               "format": "foreign_key",
                               "options": {
                                   "url": "/admin/files/file/?_popup=1&_to_field=id",
                                   "model": "files.file",
                               },
                           },
                       },
                   },
               },
           },
       }

   # Create the proxy plugin with foreign_key_paths
   VocabularyTablePlugin = JSONPluginBase.proxy(
       "vocabulary_table",
       verbose_name="Vocabulary Table",
       schema=SCHEMA,
       foreign_key_paths={
           "files.file": ["items[*].audiofile", "items[*].example_audiofile"],
       },
   )

The ``foreign_key_paths`` parameter:

- **Key**: Model label in the format ``"app_label.model_name"``
- **Value**: List of JMESPath expressions that locate foreign key values in the JSON data
- Supports complex paths including array wildcards (``[*]``) for nested structures

When ``foreign_key_paths`` is omitted, it is derived from the schema: every
foreign key field naming its model in ``options`` (or ``x-options``) is found
by following ``properties`` and ``items``, e.g. ``{"files.file":
["items[*].audiofile", "items[*].example_audiofile"]}`` for the schema above.
Pass ``foreign_key_paths`` explicitly for fields without a ``model`` or for
fields the derivation can't reach (inside ``anyOf``, ``$ref`` etc.); explicit
paths replace the derived ones. Pass ``{}`` to track no foreign keys at all.

This provides two main benefits:

1. **Referential Integrity**: When combined with ``register_foreign_key_reference()``, it automatically prevents referenced models from being deleted while they're in use
2. **Admin Display**: In the admin interface (via ``JSONPluginInline``), foreign key values are automatically resolved to display human-readable labels

The labels need the ``model`` option of the foreign key fields (see
`Displaying Foreign Key Labels`_). In plugins it may be left out:
``JSONPluginInline`` takes the model from ``foreign_key_paths`` if the path is
a simple one, i.e. names separated by dots, optionally followed by ``[*]``,
``[]`` or an index (e.g. ``items[*].file``). A ``model`` set in the schema
takes precedence.

Setting Up Referential Integrity
"""""""""""""""""""""""""""""""""

After defining your plugin proxy classes, register them to maintain referential integrity:

.. code-block:: python

   # Register foreign key relationships for all plugins
   ChapterStructuredData.register_foreign_key_reference(
       File,  # The model being referenced
       name="referenced_files",  # Name for the M2M relationship
   )

This will automatically:

- Extract foreign key values from your JSON data using the ``foreign_key_paths`` defined in each plugin
- Create many-to-many relationships to track these references
- Prevent deletion of referenced models when they're in use

The ``foreign_key_paths`` approach is more maintainable than manually writing getter functions, especially when dealing with nested arrays or multiple foreign key fields in your JSON schema.

System checks
"""""""""""""

Foreign keys which no path finds are neither protected nor described in the
admin, so the system checks compare ``foreign_key_paths`` with the schema of
each proxy:

- ``django_json_schema_editor.E002``: A path doesn't lead to a
  ``foreign_key`` field. Only simple paths can be checked (names separated by
  dots, optionally followed by ``[*]``, ``[]`` or an index).
- ``django_json_schema_editor.E003``: A ``foreign_key`` field isn't covered by
  any path.
- ``django_json_schema_editor.E004``: The ``model`` of a ``foreign_key`` field
  differs from the model whose paths reach it.
- ``django_json_schema_editor.E005``: A model in ``foreign_key_paths`` hasn't
  been registered with ``register_foreign_key_reference()`` on the base class.
- ``django_json_schema_editor.E006``: A model in ``foreign_key_paths`` doesn't
  exist.
- ``django_json_schema_editor.W002``: The schema contains ``foreign_key``
  fields which can't be checked, e.g. inside ``anyOf``, ``$defs`` or
  ``patternProperties``.

Add checks you don't want to ``SILENCED_SYSTEM_CHECKS``.

Proxy Types and References
^^^^^^^^^^^^^^^^^^^^^^^^^^

The proxies and their foreign key paths are available on the base class:

- ``Base.proxy_types()`` returns ``{type: proxy class}``.
- ``Base.proxy_for_type(type)`` returns the proxy class of a type and raises
  ``KeyError`` for unknown types.
- ``Base.foreign_key_paths_for_type(type)`` returns ``{model: [paths]}``.

Objects referenced by a plugin (e.g. for rendering it) are returned by
``plugin.referenced_objects(model)`` (a model class or label) as a dict keyed
by the primary key as a string, as it is stored in the JSON data; other keys
are converted. The result is cached on the instance.
``prefetch_referenced_objects(plugins, model)`` loads them for many plugins
with one query. In templates:

.. code-block:: html+django

   {% load json_schema_editor %}
   {% with files=plugin|referenced_objects:"files.file" %}
     {% for item in plugin.data.items %}
       {% with file=files|lookup:item.audiofile %}...{% endwith %}
     {% endfor %}
   {% endwith %}

The other direction, the plugins referencing an object (e.g. for a "used in"
list in the admin of the referenced model), needs a model registered with
``register_foreign_key_reference()``:

.. code-block:: python

   from django_json_schema_editor.plugins import referencing_plugins

   # A queryset of the plugins referencing file, only vocabulary tables when
   # called on the proxy. Add .downcast() for instances of the proxies.
   ChapterStructuredData.referencing(file)
   VocabularyTablePlugin.referencing(file)

   # {base: queryset} for all plugin bases registering the model of file
   referencing_plugins(file)

Extending Proxy Plugins with Mixins
^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^^

When creating proxy plugins with ``JSONPluginBase.proxy()``, you can add custom functionality using the ``mixins`` parameter:

.. code-block:: python

   from django_json_schema_editor.plugins import JSONPluginBase

   class RenderMixin:
       def render(self):
           """Custom rendering logic for this plugin type."""
           return f"<div>{self.data.get('content', '')}</div>"

   TextPlugin = JSONPluginBase.proxy(
       "text",
       verbose_name="Text Block",
       schema={
           "type": "object",
           "properties": {
               "content": {"type": "string", "format": "prose"},
           },
       },
       mixins=[RenderMixin],
   )

**Why mixins instead of subclassing?** Proxy plugins created with ``.proxy()`` are automatically registered in an internal map. This registration enables the QuerySet's ``.downcast()`` method to return the correct proxy class for each plugin type. If you were to subclass the returned proxy further, those subclasses wouldn't be registered, and ``.downcast()`` would return the base proxy instead of your extended version.

The ``mixins`` parameter accepts a list or tuple of mixin classes that will be added to the proxy's method resolution order (MRO), allowing you to:

- Add custom methods and properties
- Override base class behavior
- Share functionality across multiple plugin types

Unknown Proxy Types
~~~~~~~~~~~~~~~~~~~

When the database contains plugins whose type hasn't been registered using
``.proxy()`` (for example because a plugin type has been removed from the
code), ``.downcast()`` raises a ``KeyError``. Use ``.downcast(strict=False)``
to skip those plugins and log an error instead so that the rest of the content
can still be rendered, e.g. in production. Override ``get_queryset()`` (which
is used by django-content-editor and feincms3 when loading plugins) to change
the behavior for a plugin class. How environments are detected is up to you,
for example:

.. code-block:: python

   class JSONPlugin(JSONPluginBase, ArticlePlugin):
       @classmethod
       def get_queryset(cls):
           return cls.objects.downcast(strict=env("ENVIRONMENT") != "production")

Jedison (experimental)
----------------------

`json-editor <https://github.com/json-editor/json-editor>`__ is in
maintenance mode. `Jedison <https://github.com/germanbisurgi/jedison>`__, by
one of its former maintainers, is its actively developed successor. It can be
used instead of json-editor:

.. code-block:: python

   JSON_SCHEMA_EDITOR_BACKEND = "jedison"  # Default: "jsoneditor"

The ``config`` passed to fields is handed to Jedison as is, so it has to use
`Jedison's options <https://germanbisurgi.github.io/jedison-docs/>`__.
``JSONEDITORWIDGET_DEFAULT_CONFIG`` only applies to json-editor.

Differences to json-editor:

- Only the whole value can be edited as JSON ("Edit JSON"), there is no
  "Properties" dialog. Keys which the schema doesn't know (any more) are kept
  and can be removed by editing the JSON.
- Text fields, including rich text, update the value when they are left (or
  when the form is submitted), not while typing.

Migrating schemas from json-editor
~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~~

json-editor reads its UI options from ``format`` and ``options``, Jedison from
``x-`` keys and ``x-options``. Schemas written for json-editor keep working:
their keys are translated when the editor is rendered. The system check
``django_json_schema_editor.W001`` lists them for each field and plugin, so
that they can be updated over time (or silenced using
``SILENCED_SYSTEM_CHECKS``). Schemas which are only passed to a form field
(``JSONEditorField(schema=...)``) aren't checked.

=================================================  ================================================
json-editor                                        Jedison
=================================================  ================================================
``"format": "table"`` (array of objects)           ``"x-format": "table-object"``
``"format": "table"`` (other arrays)               ``"x-format": "table"``
``"format": "tabs"`` / ``"tabs-top"``              ``"x-format": "nav-vertical"`` / ``"nav-horizontal"``
``"format": "grid"`` / ``"grid-strict"``           ``"x-format": "grid"``
``"format": "checkbox"`` (boolean)                 ``"x-format": "checkbox"``
``"format": "checkbox"`` (array of enum values)    (removed, Jedison uses checkboxes anyway)
``"format": "textarea"``                           ``"x-format": "textarea"``
``"format": "radio"``                              ``"x-format": "radios"``
``"propertyOrder": 1``                             ``"x-propertyOrder": 1``
``"options": {"enum_titles": [...]}``              ``"x-options": {"enumTitles": [...]}``
``"options": {"grid_columns": 6}``                 ``"x-options": {"gridColumns": 6}``
``"options": {...}`` (anything else)               ``"x-options": {...}``
``"options": {"grid_break": true}``                ``"x-options": {"grid": {"newRow": true}}`` on the following property
``"headerTemplate"``                               (removed, no equivalent for plain arrays)
=================================================  ================================================

``"format": "foreign_key"`` and ``"format": "prose"`` stay as they are, only
their ``options`` become ``x-options``:

.. code-block:: python

   {
       "type": "string",
       "format": "foreign_key",
       "x-options": {
           "url": "/admin/files/file/?_popup=1&_to_field=id",
           "model": "files.file",
       },
   }

Schemas are often Python code using ``gettext``, so they can't be rewritten
automatically. Work through the hints of the system check field by field.

Development
-----------

To set up the development environment:

1. Clone the repository
2. Install development dependencies:

   .. code-block:: bash

      pip install -e ".[tests,prose]"

Code Quality
~~~~~~~~~~~~

This project uses several tools to maintain code quality:

- **pre-commit**: We use pre-commit hooks to ensure consistent code style and quality
- **ruff**: For Python linting and formatting
- **biome**: For JavaScript and CSS linting and formatting

To set up pre-commit:

.. code-block:: bash

   uv tool install pre-commit
   pre-commit install

The pre-commit configuration includes:

- Basic file checks (trailing whitespace, merge conflicts, etc.)
- Django upgrade checks
- Ruff for Python linting and formatting
- Biome for JavaScript and CSS linting and formatting
- pyproject.toml validations

Running Tests
~~~~~~~~~~~~~

.. code-block:: bash

   pytest

Contributing
------------

Contributions are welcome! Please feel free to submit a Pull Request.

License
-------

This project is licensed under the MIT License.
