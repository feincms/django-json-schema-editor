/* global Jedison */

window.__djse_foreignKeys = {}

// Custom editors register themselves here (foreign_key.js, prose_editor.js)
window.__djse_customEditors = window.__djse_customEditors || []

document.addEventListener("DOMContentLoaded", () => {
  const editors = document.querySelectorAll(".django_json_schema_editor")
  for (const el of editors) {
    const textarea = el.querySelector("textarea")
    if (textarea && !textarea.id.includes("__prefix__")) {
      initEditor(el)
    }
  }

  django.jQuery(document).on("formset:added", (event) => {
    const editors = event.target.querySelectorAll(".django_json_schema_editor")
    for (const el of editors) {
      initEditor(el)
    }
  })
})

let editorIndex = 0

const initEditor = (el) => {
  if (el.dataset.foreignKey) {
    Object.assign(window.__djse_foreignKeys, JSON.parse(el.dataset.foreignKey))
  }

  const input = el.querySelector("textarea")
  const config = JSON.parse(el.dataset.editorConfig)

  let value
  if (input.value && (value = JSON.parse(input.value)) !== null) {
    config.data = value
  }

  const id = `djse${++editorIndex}`
  const container = document.createElement("div")
  container.className = "djse-jedison"
  el.append(container)

  const editor = new Jedison.Create({
    ...config,
    container,
    // Unique IDs and names for the generated inputs
    id,
    // Jedison adds a hidden input with the JSON; don't submit it, the
    // textarea already contains the value.
    hiddenInputAttributes: { id: `${id}-json`, name: "" },
    theme: new window.DjangoJedisonTheme(),
    customEditors: window.__djse_customEditors,
  })

  const update = () => {
    input.value = JSON.stringify(editor.getValue())
  }
  // Fill the textarea right away so that values completed by the editor
  // (e.g. required properties) are saved even if nothing is edited.
  update()
  editor.on("change", update)
  el.jedison = editor

  performance.mark("djse:editor-ready")
}

// Jedison (and our prose editor) only update their value when a field is
// left. Leave the field when the form is submitted directly from within it,
// e.g. with ctrl-s in django-content-editor, so that the edit isn't lost.
// Updating on every keystroke instead would rebuild some editors (e.g. tabs)
// while typing.
document.addEventListener(
  "submit",
  () => {
    const active = document.activeElement
    if (active?.closest(".djse-jedison")) {
      active.blur()
    }
  },
  true,
)
