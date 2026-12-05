/** @odoo-module **/

import {
    clickOnSave,
    clickOnSnippet,
    insertSnippet,
    registerWebsitePreviewTour,
    selectElementInWeSelectWidget,
} from "@website/js/tours/tour_utils";

registerWebsitePreviewTour(
    "ecourses_project_snippet_tour",
    { url: "/", edition: true },
    () => [
        ...insertSnippet({ id: "s_ecourses_project", name: "Projektas", groupName: "Content" }),
        ...clickOnSnippet({ id: "s_ecourses_project", name: "Projektas" }),
        ...selectElementInWeSelectWidget("project_picker_opt", "Muzikos kursas", true),
        {
            content: "Bloke rodomas pasirinktas projektas",
            trigger: ":iframe .s_ecourses_project[data-project-id] .s_ecourses_project_label:contains(Muzikos kursas)",
        },
        ...clickOnSave(),
        {
            content: "Išsaugojus rodomas projekto iframe",
            trigger: ':iframe .s_ecourses_project iframe.s_ecourses_project_frame[src*="/embed"]',
        },
    ]
);

registerWebsitePreviewTour(
    "ecourses_project_inner_snippet_tour",
    { url: "/", edition: true },
    () => [
        {
            content: "Blokas „Projektas“ matomas „Inner content“ sąraše",
            trigger: '#oe_snippets .oe_snippet[name="Projektas"] .oe_snippet_thumbnail',
        },
    ]
);
