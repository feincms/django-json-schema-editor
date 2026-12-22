Change log
==========

Next version
------------

0.16a5 (2026-12-22)
-------------------

- Updated the vendored Jedison from 1.32.2 to 1.32.5.

0.16a4 (2026-12-22)
-------------------

- Fixed tabs (``nav-vertical`` and ``nav-horizontal``) in the Jedison theme:
  clicking a tab didn't show its content, and the content of horizontal tabs
  was only one grid column wide.

0.16a3 (2026-12-09)
-------------------

- ``JSONPluginInline`` takes the ``model`` of foreign key fields without one
  from ``foreign_key_paths``. Their referenced objects' labels weren't shown.
- ``JSONPluginBase.proxy()`` derives ``foreign_key_paths`` from the schema's
  foreign key fields naming their ``model`` when they are omitted. Those
  references are now protected and validated if the base registers them with
  ``register_foreign_key_reference()``; pass ``foreign_key_paths={}`` to keep
  the old behavior.
- Added system checks comparing the ``foreign_key_paths`` of JSON plugins with
  their schemas (``E002`` to ``E006``, ``W002``).
- The model labels in ``foreign_key_paths`` are case insensitive.
- Added ``django_json_schema_editor.schema.foreign_key_field()`` returning
  the schema of a foreign key field with a lookup in the admin. Foreign key
  fields with a ``model`` but without ``url`` get the URL of the model's
  admin changelist.
- Added a public API for the proxies of JSON plugins and their references:
  ``proxy_types()``, ``proxy_for_type()``, ``foreign_key_paths_for_type()``,
  ``referencing()`` and ``referenced_objects()`` on ``JSONPluginBase``,
  ``referencing_plugins()`` and ``prefetch_referenced_objects()`` in
  ``django_json_schema_editor.plugins`` and the ``referenced_objects`` and
  ``lookup`` template filters in the ``json_schema_editor`` library.
- ``JSONField(schema=...)`` accepts the name of an attribute of the model
  class or a callable receiving the model class, e.g. for proxies with their
  own schemas. The schema of every class defining it is checked, admins of
  proxies use theirs with ``JSONSchemaAdminMixin``.
- ``JSONEditorField`` warns about json-editor keys in schemas passed to it
  directly with the Jedison backend, since the system checks don't see them.

0.16a2 (2026-12-05)
-------------------

- Prose editors are created when they come near the viewport or receive
  focus instead of all at once, like django-prose-editor's
  ``initializeEditors``. Schemas with many prose fields load much faster.

0.16a1 (2026-12-05)
-------------------

- Dropped Python 3.9; django-js-asset 5 requires Python 3.10 anyway.
- Added `Jedison <https://github.com/germanbisurgi/jedison>`__ as an
  experimental alternative to json-editor, enabled with
  ``JSON_SCHEMA_EDITOR_BACKEND = "jedison"``. Schemas written for json-editor
  are translated, the system check ``django_json_schema_editor.W001`` lists
  their json-editor keys.

0.15.1 (2026-10-27)
-------------------

- Stopped loading the prose editor plugin when django-prose-editor isn't
  installed; its imports couldn't be resolved and produced a JavaScript error.

0.15 (2026-10-26)
-----------------

0.15a5 (2026-10-21)
-------------------

- Added ``downcast(strict=False)`` to skip JSON plugins with unknown proxy
  types and log an error instead of crashing.

0.15a4 (2026-10-20)
-------------------

- Switched from the deprecated ``JS(src, {...})`` form of django-js-asset to
  ``Script(src, **attrs)``.

0.15a3 (2026-10-02)
-------------------

- Changed ``JSONPluginBase.proxy`` and the JSON field's model reference
  functionality to automatically inject the created models into the module
  containing the models or fields so that ``manage.py shell`` can automatically
  import them (as ``<PluginClass>_<type_name>`` and
  ``<model_name>_<app_label>_<to_model_name>_ref``) and stops complaining about
  import errors. Existing module attributes with the same name are left
  untouched.

0.15a2 (2026-09-30)
-------------------

- Updated the code to use the new import map implementaton of django-js-asset
  5.0a1.
- Fix the flaky integration tests (hopefully).
- Use a nicer layout for the JSON editor buttons.

0.15a1 (2026-09-28)
-------------------

- Fixed the broken presentation of the JSON and properties buttons in Django
  6.1.

0.14 (2026-08-27)
-----------------

- Improve german translations.
- Added Django 6.1, Python 3.14.
- Stopped rejecting fields which may be left empty and were: a blank value now
  falls back to the emptiness the schema asks for (``{}`` for an object, ``[]``
  for an array, the schema's own ``default`` if it has one) instead of failing
  validation with e.g. ``data must be object``. This makes plugins whose schema
  has no properties at all saveable -- nothing ever writes into their editor,
  so an empty submission was the only one they had.


0.13 (2026-06-11)
-----------------

- Fixed the material icons icon size to only apply to JSON editor buttons.
- Updated the django-js-asset and django-prose-editor dependencies, reworked
  the code to use the new importmap support in django-js-asset>=4.


0.12 (2025-12-04)
-----------------

- Added the material icons library and added the iconlib integration for it to
  the JSON editor by default.
- Added official compatibility with Django 6.0, dropped 5.1 from CI (we still
  support 4.2).


0.11 (2025-11-19)
-----------------

- **Backwards incompatible**: Changed the ``JSONPluginBase.proxy`` classmethod
  signature. The ``**class_dict`` parameter (introduced in 0.10) has been
  replaced with a ``mixins`` parameter that accepts a list or tuple of mixin
  classes. This provides a cleaner, more explicit pattern for extending proxy
  plugin functionality.

  Before (0.10 only)::

      MyPlugin = JSONPluginBase.proxy(
          "my_plugin",
          schema={...},
          custom_method=lambda self: "value",  # Added to class body
      )

  After::

      class MyMixin:
          def custom_method(self):
              return "value"

      MyPlugin = JSONPluginBase.proxy(
          "my_plugin",
          schema={...},
          mixins=[MyMixin],
      )

  The ``meta`` parameter (introduced in 0.10) continues to work for adding
  attributes to the ``Meta`` class. The ``verbose_name`` parameter also
  continues to work as before.

0.10 (2025-11-17)
-----------------

- Cleaned up the implementation, added ``paths_to_pks`` to the fields module
  for reuse.
- **Backwards incompatible**: Changed the ``JSONPluginBase.proxy`` classmethod
  to add keyword arguments passed to it to the class and not to the ``Meta``
  class. To add to the ``Meta`` class, use the ``meta`` keyword argument. The
  ``verbose_name`` argument which is also used in the documentation continues
  to work.

0.9 (2025-11-13)
----------------

- **Backwards incompatible change to ``JSONPluginBase``** The JSON pointer
  usage has been replaced by jmespath usage. ``__str__`` values in schemas for
  the ``JSONPluginBase`` should be updated for the new syntax (for example,
  ``object.title`` instead of ``/object/title``), otherwise the code acts as if
  they weren't there. Failures are silent because crashes aren't worth it.
  Removed the ``jsonpointer`` extra and instead added a hard dependency on
  ``jmespath``.
- Be more careful in ``JSONPluginBase.__str__`` to actually return strings.
- Allowed forwarding more config options to the configurable prose editor, not
  just extensions.
- Added a more streamlined way to use foreign key references when using the
  ``JSONPluginBase``, see ``foreign_key_paths`` and
  ``register_foreign_key_reference`` in the documentation. The new
  functionality allows preventing deletion of referenced objects and showing a
  description of the referenced object (like Django's own ``raw_id_fields``)
  with less steps.


0.8 (2025-09-25)
----------------

- Fixed the initialization of the JSON editor when we start with null values.
- Changed the ID attributes of generated elements to hopefully be unique by
  using a unique ``form_name_root`` per editor instance.
- Added optional support for self-describing JSON plugins using JSON pointers.


0.7 (2025-09-05)
----------------

- Reverted the ``required_by_default`` change, it was bad (tm) because it
  didn't allow removing existing properties at all. Better learn setting the
  ``required`` properties explicitly!


0.6 (2025-09-05)
----------------

- Added validation for foreign key references to provide meaningful error
  messages instead of server crashes when invalid primary keys are entered.
- Fixed the error where edits could be lost by automatically dispatching
  ``change`` events when seeing ``input`` events to trigger the JSON editor's
  ``onChange`` updates.

0.5 (2025-06-26)
----------------

- Fixed the size of checkboxes in the JSON editor.
- Added configurable extensions support for the prose editor, allowing
  customization of available formatting options.


0.4 (2025-03-24)
----------------

- Added a simple e2e test suite.
- Improved the prose editor integration, added the required importmap
  dependency.
- Expanded the README a lot.


0.3 (2025-03-20)
----------------

- Fixed the JSON plugin data reference handling.
- Added a ``[prose]`` extra depending on the newest alpha version of
  django-prose-editor.


0.2 (2024-12-04)
----------------

- Included the `django-prose-editor
  <https://django-prose-editor.readthedocs.io/>`__ support by default, it's a
  small file without much impact as long as the editor itself isn't loaded. The
  minimum supported version of django-prose-editor is 0.10a5.
- Updated the JSON editor to 2.15.2.


0.1 (2024-08-02)
----------------

- Initial beta release.
