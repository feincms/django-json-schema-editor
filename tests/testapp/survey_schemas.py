"""
Schemas modelled on those of the projects which use this package heavily,
reduced to the json-editor features they use. Each comes with a sample value.
"""

FILE_OPTIONS = {
    "url": "/admin/testapp/file/?_popup=1&_to_field=id",
    "model": "testapp.file",
}
PROSE_OPTIONS = {"extensions": {"Bold": True, "Italic": True}}

# Tabs with tables containing prose and foreign keys
UNIT_SCHEMA = {
    "$schema": "https://json-schema.org/draft/2020-12/schema",
    "type": "object",
    "title": "Unit",
    "properties": {
        "style": {
            "type": "string",
            "title": "Style",
            "enum": ["default", "language-support"],
            "options": {"enum_titles": ["Normal", "Language Support"]},
            "propertyOrder": 2,
        },
        "title": {"type": "string", "title": "Title", "propertyOrder": 1},
        "sequences": {
            "type": "array",
            "title": "Sequences",
            "format": "tabs",
            "propertyOrder": 3,
            "items": {
                "type": "object",
                "title": "Sequence",
                "properties": {
                    "name": {"type": "string", "title": "Name", "propertyOrder": 1},
                    "words": {
                        "type": "array",
                        "title": "Words",
                        "format": "table",
                        "propertyOrder": 2,
                        "items": {
                            "type": "object",
                            "title": "Word",
                            "properties": {
                                "english": {
                                    "type": "string",
                                    "title": "English",
                                    "minLength": 1,
                                    "propertyOrder": 10,
                                },
                                "german": {
                                    "type": "string",
                                    "title": "German",
                                    "format": "prose",
                                    "options": PROSE_OPTIONS,
                                    "propertyOrder": 20,
                                },
                                "audio": {
                                    "type": "string",
                                    "title": "Audio",
                                    "format": "foreign_key",
                                    "options": FILE_OPTIONS,
                                    "propertyOrder": 30,
                                },
                            },
                        },
                    },
                },
            },
        },
    },
}
UNIT_DATA = {
    "title": "Unit 1",
    "style": "language-support",
    "sequences": [
        {
            "name": "First",
            "words": [
                {
                    "english": "dog",
                    "german": "<p><strong>Hund</strong></p>",
                    "audio": "",
                },
                {"english": "cat", "german": "<p>Katze</p>", "audio": ""},
            ],
        },
        {"name": "Second", "words": []},
    ],
}

# The same with the tabs above the content
UNIT_TABS_TOP_SCHEMA = {
    **UNIT_SCHEMA,
    "properties": {
        **UNIT_SCHEMA["properties"],
        "sequences": {
            **UNIT_SCHEMA["properties"]["sequences"],
            "format": "tabs-top",
        },
    },
}

# Grid-strict object with checkboxes
GRID_PROPERTIES = (
    {
        "enableLists": {
            "type": "boolean",
            "format": "checkbox",
            "title": "enable lists",
            "options": {"grid_columns": "3"},
            "default": True,
        },
        "enableSubSuperscript": {
            "type": "boolean",
            "format": "checkbox",
            "title": "enable sub-/superscript",
            "options": {"grid_columns": 3, "grid_break": True},
            "default": True,
        },
    }
    | {
        f"enableColor{index}": {
            "type": "boolean",
            "format": "checkbox",
            "title": f"enable color {index + 1}",
            "options": {"grid_columns": "3"},
            "default": True,
        }
        for index in range(4)
    }
    | {
        "fullWidth": {
            "type": "string",
            "format": "prose",
            "title": "full width",
            "options": {"grid_columns": 12},
        },
    }
)
GRID_SCHEMA = {
    "type": "object",
    "format": "grid-strict",
    "properties": GRID_PROPERTIES,
    "required": list(GRID_PROPERTIES),
}
GRID_DATA = {
    key: index % 2 == 0 if GRID_PROPERTIES[key]["type"] == "boolean" else "<p>x</p>"
    for index, key in enumerate(GRID_PROPERTIES)
}

# Array of objects with a nested array
GROUPS_SCHEMA = {
    "type": "object",
    "title": "Downloads",
    "properties": {
        "type": {
            "type": "string",
            "title": "Type",
            "enum": ["worksheets", "commentaries"],
            "options": {"enum_titles": ["Worksheets", "Source commentaries"]},
        },
        "items": {
            "type": "array",
            "title": "Groups",
            "items": {
                "title": "Group",
                "headerTemplate": "Group {{ self.label }}",
                "type": "object",
                "properties": {
                    "label": {"title": "Label", "type": "string", "propertyOrder": 0},
                    "files": {
                        "title": "Files",
                        "type": "array",
                        "propertyOrder": 1,
                        "items": {
                            "title": "File",
                            "type": "string",
                            "format": "foreign_key",
                            "options": FILE_OPTIONS,
                        },
                    },
                },
            },
        },
    },
}
GROUPS_DATA = {
    "type": "commentaries",
    "items": [{"label": "A", "files": []}, {"label": "B", "files": []}],
}

# Foreign keys, table, enum titles
TEASERS_SCHEMA = {
    "type": "object",
    "title": "Teasers",
    "properties": {
        "layout": {
            "type": "string",
            "title": "Layout",
            "enum": ["list", "grid"],
            "options": {"enum_titles": ["List", "Grid"]},
        },
        "with_image": {"type": "boolean", "title": "With image", "format": "checkbox"},
        "levels": {
            "type": "array",
            "title": "Levels",
            "format": "checkbox",
            "uniqueItems": True,
            "items": {
                "type": "string",
                "enum": ["gs", "g", "e"],
                "options": {"enum_titles": ["GS", "G", "E"]},
            },
            "default": [],
            "description": "Only for these levels.",
        },
        "teasers": {
            "type": "array",
            "title": "Teasers",
            "format": "table",
            "minItems": 1,
            "maxItems": 4,
            "items": {
                "type": "object",
                "title": "Teaser",
                "properties": {
                    "file": {
                        "type": "string",
                        "title": "File",
                        "format": "foreign_key",
                        "options": FILE_OPTIONS,
                    },
                    "title": {"type": "string", "title": "Title"},
                },
            },
        },
    },
}
TEASERS_DATA = {
    "layout": "grid",
    "with_image": True,
    "levels": ["g"],
    "teasers": [{"file": "", "title": "x"}],
}

# Table with enum titles and a pattern
KEY_FIGURES_SCHEMA = {
    "type": "object",
    "title": "Key figures",
    "properties": {
        "figures": {
            "type": "array",
            "title": "Figures",
            "format": "table",
            "items": {
                "type": "object",
                "title": "Figure",
                "properties": {
                    "value": {
                        "type": "string",
                        "title": "Value",
                        "pattern": "^[0-9.,'% ]*$",
                    },
                    "label": {"type": "string", "title": "Label"},
                    "color": {
                        "type": "string",
                        "title": "Color",
                        "enum": ["blue", "green"],
                        "options": {"enum_titles": ["Blue", "Green"]},
                    },
                },
            },
        },
    },
}
KEY_FIGURES_DATA = {
    "figures": [
        {"value": "12.5%", "label": "Return", "color": "blue"},
        {"value": "3'000", "label": "Members", "color": "green"},
    ]
}

# Textareas, and formats which do nothing in json-editor
CAMPAIGN_SCHEMA = {
    "type": "object",
    "title": "Campaign",
    "properties": {
        "lead": {"type": "string", "title": "Lead", "format": "textarea"},
        "text": {"type": "string", "title": "Text", "format": "textarea"},
        "kicker": {"type": "string", "title": "Kicker", "format": "text"},
        "cta": {"type": "string", "title": "Call to action", "format": "string"},
        "show": {"type": "boolean", "title": "Show", "format": "checkbox"},
    },
}
CAMPAIGN_DATA = {
    "lead": "Lead\nwith two lines",
    "text": "",
    "kicker": "Kicker",
    "cta": "Go",
    "show": False,
}

# Foreign keys without "model", which is taken from the plugin's
# foreign_key_paths
MATERIAL_LIST_SCHEMA = {
    "type": "object",
    "title": "Material list",
    "properties": {
        "items": {
            "type": "array",
            "title": "Items",
            "format": "table",
            "minItems": 1,
            "items": {
                "type": "object",
                "title": "Item",
                "properties": {
                    "label": {"type": "string", "title": "Label"},
                    "file": {
                        "type": "string",
                        "title": "File",
                        "format": "foreign_key",
                        "options": {
                            "url": "/admin/testapp/file/?_popup=1&_to_field=id"
                        },
                    },
                },
            },
        },
    },
}
MATERIAL_LIST_DATA = {"items": [{"label": "Worksheet", "file": ""}]}

SURVEY = {
    "unit": (UNIT_SCHEMA, UNIT_DATA),
    "unit_tabs_top": (UNIT_TABS_TOP_SCHEMA, UNIT_DATA),
    "grid": (GRID_SCHEMA, GRID_DATA),
    "groups": (GROUPS_SCHEMA, GROUPS_DATA),
    "teasers": (TEASERS_SCHEMA, TEASERS_DATA),
    "key_figures": (KEY_FIGURES_SCHEMA, KEY_FIGURES_DATA),
    "campaign": (CAMPAIGN_SCHEMA, CAMPAIGN_DATA),
    "material_list": (MATERIAL_LIST_SCHEMA, MATERIAL_LIST_DATA),
}
