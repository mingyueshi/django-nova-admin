"use strict";
const editor = document.querySelector("[data-ops-editor]");
if (editor) {
    const status = editor.querySelector("[data-edit-state]");
    const changed = () => {
        if (status) status.textContent = "有未保存的更改";
    };
    editor.addEventListener("input", changed);
    editor.addEventListener("change", changed);
}
