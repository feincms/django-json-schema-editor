/* global Jedison */

window.__djse_customEditors = window.__djse_customEditors || []

/* Patch functions with ones emitting an 'input' event after closing the popup */
document.addEventListener("DOMContentLoaded", () => {
  const original = window.dismissRelatedLookupPopup
  window.dismissRelatedLookupPopup = (win, chosenId) => {
    // Django allows more than one popup per raw ID field, account for that.
    const input = document.getElementById(win.name.replace(/__[0-9]+$/, ""))
    original(win, chosenId)
    input.dispatchEvent(new InputEvent("input", { bubbles: true }))
  }
})
/* End patching */

const xOption = (schema, name) => schema["x-options"]?.[name]

class ForeignKeyEditor extends Jedison.EditorStringInput {
  static resolves(schema) {
    return schema.type === "string" && schema.format === "foreign_key"
  }

  build() {
    super.build()
    const { schema } = this.instance
    const { input } = this.control

    input.classList.remove("vTextField")
    input.classList.add("vForeignKeyRawIdAdminField")

    const lookup = document.createElement("a")
    lookup.className = "related-lookup"
    lookup.id = `lookup_${input.id}`
    lookup.href = xOption(schema, "url") || ""
    lookup.title = window.gettext ? window.gettext("Lookup") : "Lookup"
    lookup.setAttribute("onclick", "return showRelatedObjectLookupPopup(this);")

    this.relatedName = document.createElement("strong")

    const wrapper = document.createElement("div")
    wrapper.className = "djse-foreign-key"
    input.replaceWith(wrapper)
    wrapper.append(input, lookup, this.relatedName)
  }

  addEventListeners() {
    super.addEventListeners()
    this.control.input.addEventListener("input", () => {
      this.instance.setValue(this.control.input.value, true, "user")
    })
  }

  refreshUI() {
    super.refreshUI()
    const model = xOption(this.instance.schema, "model")
    this.relatedName.textContent =
      window.__djse_foreignKeys?.[`${model}:${this.instance.getValue()}`] ?? ""
  }
}

window.__djse_customEditors.push(ForeignKeyEditor)
