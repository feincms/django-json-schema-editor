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

function createJSONProseEditor(textarea, options, setClobber) {
  let destroyed = false
  setClobber(() => {
    destroyed = true
    cancelLazily(textarea)
  })

  let extensions = defaults
  if (Object.hasOwn(options, "extensions")) {
    extensions = options.extensions
  }

  createLazily(textarea, async () => {
    const editor = await createEditor(textarea, {
      ...options,
      extensions: { ...core, ...extensions },
    })
    if (destroyed) {
      editor?.destroy()
      return null
    }
    setClobber(() => {
      editor?.destroy()
    })
    return editor
  })
}

JSONEditor.defaults.editors.prose = class extends (
  JSONEditor.defaults.editors.string
) {
  setValue(value, initial, fromTemplate) {
    const res = super.setValue(value, initial, fromTemplate)

    if (res?.changed) {
      this.clobber?.()

      createJSONProseEditor(this.input, this.options, (clobber) => {
        this.clobber = clobber
      })
    }
  }

  build() {
    this.options.format = "textarea"
    super.build()
    this.input_type = this.schema.format // Restore original format
  }

  afterInputReady() {
    this.clobber?.()
    createJSONProseEditor(this.input, this.options, (clobber) => {
      this.clobber = clobber
    })

    this.input.addEventListener("input", (e) => {
      e.preventDefault()
      e.stopPropagation()

      this.value = this.input.value
      this.onChange(true)
    })
  }

  getNumColumns() {
    return 6
  }
}

JSONEditor.defaults.resolvers.unshift((schema) => {
  if (schema.type === "string" && schema.format === "prose") {
    return "prose"
  }
})
