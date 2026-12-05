/** @odoo-module **/

import publicWidget from "@web/legacy/js/public/public_widget";

/**
 * Blokas „Projektas“: svetainės lankytojui sukuria iframe su projektu.
 * Redagavimo režime iframe nekuriamas, rodomas tik pavadinimas (kad iframe neišsisaugotų puslapyje).
 */
publicWidget.registry.EcoursesProject = publicWidget.Widget.extend({
    selector: ".s_ecourses_project",

    start() {
        const projectId = parseInt(this.el.dataset.projectId);
        if (projectId) {
            const iframe = document.createElement("iframe");
            iframe.src = `/ecourses/project/${projectId}/embed`;
            iframe.className = "s_ecourses_project_frame";
            iframe.style.height = this.el.dataset.height || "80vh";
            iframe.setAttribute("allow", "fullscreen; autoplay; clipboard-write");
            iframe.setAttribute("allowfullscreen", "allowfullscreen");
            iframe.setAttribute("loading", "lazy");
            iframe.addEventListener("load", () => {
                // Nepaskelbtas projektas: lankytojui bloko nerodome.
                let hidden = false;
                try {
                    hidden = !!iframe.contentDocument?.body?.dataset.ecoursesHidden;
                } catch {
                    hidden = false;
                }
                this.el.classList.toggle("d-none", hidden);
            });
            const body = this.el.querySelector(".s_ecourses_project_body") || this.el;
            body.appendChild(iframe);
            this.iframeEl = iframe;
        }
        return this._super(...arguments);
    },

    destroy() {
        this.el.classList.remove("d-none");
        this.iframeEl?.remove();
        this.iframeEl = null;
        this._super(...arguments);
    },
});

export default publicWidget.registry.EcoursesProject;
