/* global Jedison */

import { createEditor } from "django-prose-editor/configurable"

const core = {
  Document: true,
  Paragraph: true,
  HardBreak: true,
  Text: true,
  Menu: true,
}
const defaults = {
  Bold: true,
  Italic: true,
  Underline: true,
  Subscript: true,
  Superscript: true,
}

/*
 * Prose editors are created when their textarea comes near the viewport or
 * receives focus, like django-prose-editor's initializeEditors: creating
 * dozens of editors nobody looks at makes pages slow. Textareas without an
 * editor still hold their value.
 */
const pending = new WeakMap()
const observer =
  "IntersectionObserver" in window
    ? new IntersectionObserver(
        (entries) => {
          for (const entry of entries) {
            if (entry.isIntersecting) createNow(entry.target)
          }
        },
        // Start one viewport height early so that editors are usually ready
        // before they scroll into view.
        { rootMargin: "100% 0px" },
      )
    : null

function createNow(textarea) {
  const create = pending.get(textarea)
  if (!create) return null
  cancelLazily(textarea)
  return create()
}

function createLazily(textarea, create) {
  if (!observer) {
    create()
    return
  }
  pending.set(textarea, create)
  observer.observe(textarea)
}

function cancelLazily(textarea) {
  pending.delete(textarea)
  observer?.unobserve(textarea)
}

document.addEventListener("focusin", async (e) => {
  if (!pending.has(e.target)) return
  const editor = await createNow(e.target)
  editor?.commands.focus()
})

class ProseEditor extends Jedison.EditorStringTextarea {
  static resolves(schema) {
    return schema.type === "string" && schema.format === "prose"
  }

  build() {
    super.build()
    this.control.container.classList.add("djse-prose")
    this.proseValue = null
    this.prose = null
  }

  addEventListeners() {
    super.addEventListeners()
    // The prose editor updates the textarea and dispatches input events on
    // every keystroke. Only update the value when the prose editor (including
    // its menu) is left: some Jedison editors (e.g. tabs) are rebuilt on
    // every change, which would take the focus away while typing.
    this.control.input.addEventListener("input", (e) => {
      e.stopPropagation()
      this.proseValue = this.control.input.value
    })
    this.control.container.addEventListener("focusout", (e) => {
      if (!this.control.container.contains(e.relatedTarget)) {
        this.commit()
      }
    })
  }

  commit() {
    const value = this.control.input.value
    if (value !== this.instance.getValue()) {
      this.instance.setValue(value, true, "user")
    }
  }

  refreshUI() {
    super.refreshUI()
    // (Re-)create the prose editor when the value was changed from outside,
    // e.g. by moving array items or by editing the JSON
    const value = this.instance.getValue()
    if (value !== this.proseValue) {
      this.proseValue = value
      this.createProse()
    }
  }

  async createProse() {
    this.destroyProse()
    const token = {}
    this.token = token

    // Jedison builds its controls before inserting them into the document,
    // but the prose editor can only be created in the document.
    const textarea = this.control.input
    while (!textarea.isConnected) {
      await new Promise((resolve) => requestAnimationFrame(resolve))
      if (this.token !== token) return
    }

    createLazily(textarea, async () => {
      const options = this.instance.schema["x-options"] || {}
      const extensions = Object.hasOwn(options, "extensions")
        ? options.extensions
        : defaults
      const editor = await createEditor(textarea, {
        ...options,
        extensions: { ...core, ...extensions },
      })
      if (this.token !== token) {
        // Replaced or destroyed in the meantime
        editor?.destroy()
        return null
      }
      this.prose = editor
      return editor
    })
  }

  destroyProse() {
    this.token = null
    cancelLazily(this.control.input)
    this.prose?.destroy()
    this.prose = null
  }

  destroy() {
    this.destroyProse()
    super.destroy()
  }
}

window.__djse_customEditors = window.__djse_customEditors || []
window.__djse_customEditors.push(ProseEditor)
