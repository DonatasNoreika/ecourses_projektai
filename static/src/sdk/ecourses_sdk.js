/*
 * ecourses.lt projektų SDK (įkeliamas į projekto HTML tik demo režimu).
 *
 * Projekto programa gali naudoti:
 *   window.ecourses.mode            – 'demo' (jei window.ecourses nėra – pilna versija)
 *   window.ecourses.isOpen(n)       – ar n-tas skyrius (nuo 1) atviras demo versijoje
 *   window.ecourses.showUpgrade(t)  – parodo pasiūlymą atrakinti pilną versiją (t – neprivalomas tekstas)
 *   window.ecourses.lock(el, n)     – pažymi mygtuką spynele; paspaudus atidaro pasiūlymą (jei skyrius n uždarytas)
 *   window.ecourses.demoAction      – {label, run}: pasiūlymo lange papildomas mygtukas, pvz. „Išbandyti demo“
 *
 * Pilnoje versijoje šis failas neįkeliamas, todėl programa turi elgtis įprastai, kai window.ecourses nėra.
 */
(function () {
    "use strict";
    var E = (window.ecourses = window.ecourses || {});
    if (E._ready) { return; }
    E._ready = true;
    E.mode = E.mode || "demo";
    E.sections = E.sections || [];

    E.isDemo = function () { return E.mode === "demo"; };
    E.isOpen = function (n) {
        return !E.isDemo() || E.sections.indexOf(Number(n)) !== -1;
    };

    function esc(t) {
        var d = document.createElement("div");
        d.textContent = t == null ? "" : String(t);
        return d.innerHTML;
    }

    function css() {
        if (document.getElementById("ecp-sdk-css")) { return; }
        var st = document.createElement("style");
        st.id = "ecp-sdk-css";
        st.textContent =
            ".ecp-ov{position:fixed;inset:0;background:rgba(15,25,40,.55);display:flex;align-items:center;justify-content:center;z-index:2147483000;font-family:system-ui,-apple-system,'Segoe UI',Roboto,sans-serif}" +
            ".ecp-dlg{background:#fff;color:#1f2933;border-radius:14px;max-width:440px;width:calc(100% - 32px);padding:28px 24px;text-align:center;box-shadow:0 20px 60px rgba(0,0,0,.3)}" +
            ".ecp-dlg h2{margin:6px 0 10px;font-size:22px}.ecp-dlg p{color:#52606d;margin:0 0 18px;line-height:1.45}" +
            ".ecp-dlg .ecp-go{display:inline-block;background:#1757b8;color:#fff;text-decoration:none;padding:13px 24px;border-radius:9px;font-weight:700;font-size:16px}" +
            ".ecp-dlg .ecp-demo{display:block;margin:12px auto 0;background:#fff;color:#1d8a4b;border:2px solid #1d8a4b;border-radius:9px;padding:11px 22px;font:700 15px system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;cursor:pointer}" +
            ".ecp-dlg .ecp-x{display:block;margin:14px auto 0;background:none;border:0;color:#5b6876;cursor:pointer;font:inherit}" +
            ".ecp-locked{opacity:.6;position:relative}.ecp-locked:after{content:' 🔒'}" +
            ".ecp-pill{position:fixed;right:14px;bottom:14px;z-index:2147482000;background:#1757b8;color:#fff;border:0;border-radius:999px;padding:10px 16px;font:600 14px system-ui,-apple-system,'Segoe UI',Roboto,sans-serif;box-shadow:0 6px 20px rgba(0,0,0,.25);cursor:pointer}";
        (document.head || document.documentElement).appendChild(st);
    }

    E.showUpgrade = function (text) {
        css();
        var old = document.querySelector(".ecp-ov");
        if (old) { old.remove(); }
        var price = E.price ? " – " + E.price : "";
        var ov = document.createElement("div");
        ov.className = "ecp-ov";
        ov.innerHTML =
            '<div class="ecp-dlg" role="dialog" aria-modal="true">' +
            '<div style="font-size:40px">🔓</div>' +
            "<h2>Atrakinkite pilną versiją</h2>" +
            "<p>" + esc(text || ("Demo versijoje atvira tik dalis „" + (E.project || "projekto") + "“. Pilnoje versijoje – visi skyriai.")) + "</p>" +
            '<a class="ecp-go" target="_top" href="' + esc(E.buyUrl || "#") + '">' + esc((E.ctaText || "Pirkti pilną versiją") + price) + "</a>" +
            (E.demoAction ? '<button type="button" class="ecp-demo">' + esc(E.demoAction.label || "Išbandyti demo") + "</button>" : "") +
            '<button type="button" class="ecp-x">' + (E.demoAction ? "Uždaryti" : "Toliau bandyti demo") + "</button></div>";
        ov.addEventListener("click", function (ev) {
            if (ev.target === ov || ev.target.classList.contains("ecp-x")) { ov.remove(); }
            if (ev.target.classList.contains("ecp-demo")) { ov.remove(); E.demoAction.run(); }
        });
        document.body.appendChild(ov);
    };

    E.lock = function (el, n, text) {
        if (!el || E.isOpen(n)) { return false; }
        css();
        el.classList.add("ecp-locked");
        el.setAttribute("title", "Pilnoje versijoje");
        el.onclick = null;
        el.addEventListener("click", function (ev) {
            ev.preventDefault();
            ev.stopImmediatePropagation();
            E.showUpgrade(text);
        }, true);
        return true;
    };

    function pill() {
        if (!E.isDemo() || E.noPill) { return; }
        try {
            // Svetainės demo puslapis jau turi viršutinę juostą su mygtuku.
            if (window.parent !== window && window.parent.document.querySelector(".ecp-demobar")) { return; }
        } catch (e) { /* kitas domenas */ }
        css();
        var b = document.createElement("button");
        b.type = "button";
        b.className = "ecp-pill";
        b.textContent = "🔓 " + (E.demoNote || "Demo versija") + " · Atrakinti";
        b.onclick = function () { E.showUpgrade(); };
        document.body.appendChild(b);
    }
    if (document.readyState === "loading") {
        document.addEventListener("DOMContentLoaded", pill);
    } else {
        pill();
    }
})();
