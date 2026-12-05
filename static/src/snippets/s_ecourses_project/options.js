/** @odoo-module **/

import options from "@web_editor/js/editor/snippets.options";

options.registry.EcoursesProject = options.Class.extend({
    init() {
        this._super(...arguments);
        this.orm = this.bindService("orm");
    },

    async start() {
        await this._super(...arguments);
        await this._updateLabel();
    },

    async setProject(previewMode, widgetValue, params) {
        this.$target[0].dataset.projectId = widgetValue || "";
        await this._updateLabel();
    },

    async _updateLabel() {
        const labelEl = this.$target[0].querySelector(".s_ecourses_project_label");
        if (!labelEl) {
            return;
        }
        const projectId = parseInt(this.$target[0].dataset.projectId);
        let text = "Projektas: pasirinkite projektą bloko nustatymuose dešinėje.";
        if (projectId) {
            const [project] = await this.orm.read("ecourses.project", [projectId], ["name", "slug"]);
            text = project ? `Projektas: ${project.name} (/p/${project.slug})` : "Projektas nerastas";
        }
        if (labelEl.textContent !== text) {
            labelEl.textContent = text;
        }
    },

    _computeWidgetState(methodName, params) {
        if (methodName === "setProject") {
            return this.$target[0].dataset.projectId || "";
        }
        return this._super(...arguments);
    },
});

export default {
    EcoursesProject: options.registry.EcoursesProject,
};
