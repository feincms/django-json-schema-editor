/* global Jedison */

/*
 * Django admin theme for Jedison
 *
 * Builds on Jedison's plain HTML theme and adds the class names Django's
 * admin CSS already styles. Colours come from django_theme.css, which only
 * uses the admin's CSS variables.
 */

// Texts which Jedison doesn't translate (because it only shows icons)
const translations = {
  de: { Copy: "Kopieren", Apply: "Übernehmen" },
}
const t = (text) =>
  translations[document.documentElement.lang?.split("-")[0]]?.[text] ?? text

// Compact buttons for array items: a symbol, the label stays available as
// title and for screen readers.
const compact = (button, symbol) => {
  const label = button.textContent.trim()
  button.title = label
  button.setAttribute("aria-label", label)
  button.classList.add("djse-compact")
  button.querySelector("span").textContent = symbol
  return button
}

window.DjangoJedisonTheme = class DjangoJedisonTheme extends Jedison.Theme {
  getButton(config) {
    const button = super.getButton(config)
    button.classList.add("button")
    return button
  }

  getDeleteItemBtn(config) {
    const button = compact(super.getDeleteItemBtn(config), "✕")
    button.classList.add("djse-delete")
    return button
  }

  getMoveUpItemBtn(config) {
    return compact(super.getMoveUpItemBtn(config), "↑")
  }

  getMoveDownItemBtn(config) {
    return compact(super.getMoveDownItemBtn(config), "↓")
  }

  getArrayBtnAdd(config) {
    const button = super.getArrayBtnAdd(config)
    button.querySelector("span").textContent = `+ ${config.content}`
    return button
  }

  getRadioFieldset() {
    // Jedison uses this fieldset for checkbox lists too, not only for radio
    // buttons
    const fieldset = super.getRadioFieldset()
    fieldset.removeAttribute("style")
    fieldset.classList.add("djse-choices")
    return fieldset
  }

  getInputControl(config) {
    const control = super.getInputControl(config)
    control.input.style.removeProperty("width")
    if (["text", "url", "email", "tel"].includes(config.type)) {
      control.input.classList.add("vTextField")
    }
    return control
  }

  getTextareaControl(config) {
    const control = super.getTextareaControl(config)
    control.input.style.removeProperty("width")
    control.input.classList.add("vLargeTextField")
    control.input.rows = 3
    return control
  }

  getSelectControl(config) {
    const control = super.getSelectControl(config)
    control.input.style.removeProperty("width")
    return control
  }

  getDescription(config) {
    const description = super.getDescription(config)
    description.classList.add("help")
    return description
  }

  getErrorFeedback(config) {
    const feedback = super.getErrorFeedback(config)
    feedback.classList.add("errorlist")
    return feedback
  }

  getJsonData(config) {
    const jsonData = super.getJsonData(config)
    // Jedison only gives these buttons icons, and we don't use an icon set
    jsonData.copyBtn.querySelector("span").textContent = t("Copy")
    jsonData.saveBtn.querySelector("span").textContent = t("Apply")
    jsonData.saveBtn.classList.add("default", "jedi-json-data-save")
    jsonData.control.querySelector("label").textContent = "JSON"
    const buttons = document.createElement("div")
    buttons.className = "djse-dialog-buttons"
    buttons.append(jsonData.copyBtn, jsonData.saveBtn)
    jsonData.dialog.append(buttons)
    return jsonData
  }

  getNavRow(variant, config) {
    if (variant !== "horizontal") return super.getNavRow(variant, config)
    // Jedison puts horizontal tabs into grid columns, and the content column
    // (jedi-col-md-0) would only be one column of the 12 column grid wide
    const row = document.createElement("div")
    row.className = "djse-nav-horizontal"
    return {
      row,
      tabListCol: document.createElement("div"),
      tabContentCol: document.createElement("div"),
    }
  }

  getTab(config) {
    const tab = super.getTab(config)
    tab.list.classList.toggle("active", !!config.active)
    tab.link.classList.toggle("active", !!config.active)
    // Jedison only remembers the active tab and leaves showing its pane to
    // the theme (the Bootstrap themes rely on Bootstrap's tab script)
    tab.link.addEventListener("click", (event) => {
      event.preventDefault()
      for (const item of tab.list.parentElement.children) {
        const active = item === tab.list
        item.classList.toggle("active", active)
        item.querySelector(".jedi-nav-link")?.classList.toggle("active", active)
      }
      const pane = document.getElementById(`tab-pane-${config.id}`)
      for (const sibling of pane?.parentElement.children ?? []) {
        sibling.classList.toggle("active", sibling === pane)
      }
    })
    return tab
  }

  setTabPaneAttributes(element, active, id) {
    super.setTabPaneAttributes(element, active, id)
    element.classList.toggle("active", !!active)
  }
}
