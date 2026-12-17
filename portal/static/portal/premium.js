(function () {
    "use strict";

    function ready(callback) {
        if (document.readyState === "loading") {
            document.addEventListener("DOMContentLoaded", callback, { once: true });
        } else {
            callback();
        }
    }

    ready(function () {
        const reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

        document.querySelectorAll(".dropdown").forEach(function (dropdown) {
            const trigger = dropdown.querySelector(":scope > button[aria-haspopup='true'], :scope > a[aria-haspopup='true']");
            if (!trigger) return;
            trigger.addEventListener("keydown", function (event) {
                if (event.key === "ArrowDown") {
                    event.preventDefault();
                    trigger.click();
                    const firstItem = dropdown.querySelector(".dropdown-menu a, .dropdown-menu button");
                    if (firstItem) firstItem.focus();
                }
            });
        });

        const mobileMenuBtn = document.getElementById("mobileMenuBtn");
        const appShell = document.getElementById("appShell");
        if (mobileMenuBtn && appShell) {
            document.querySelectorAll(".sidebar-nav a").forEach(function (link) {
                link.addEventListener("click", function () {
                    if (window.matchMedia("(max-width: 991px)").matches) {
                        appShell.classList.remove("mobile-sidebar-open");
                        mobileMenuBtn.setAttribute("aria-expanded", "false");
                    }
                }, { once: false });
            });
        }

        document.querySelectorAll(".story-modal, .lightbox").forEach(function (overlay) {
            overlay.addEventListener("mousedown", function (event) {
                if (event.target === overlay) {
                    const close = overlay.querySelector("[data-modal-close], .story-cancel, .lightbox-close");
                    if (close) close.click();
                }
            });
        });

        document.querySelectorAll('.story-modal.open, .lightbox.open').forEach(function (overlay) {
            const focusTarget = overlay.querySelector("input, button, [tabindex='0']");
            if (focusTarget) focusTarget.focus();
        });

        document.addEventListener("keydown", function (event) {
            if (event.key !== "Escape") return;
            document.querySelectorAll(".story-modal.open, .lightbox.open").forEach(function (overlay) {
                const close = overlay.querySelector("[data-modal-close], .lightbox-close");
                if (close) close.click();
            });
        });

        document.querySelectorAll('a[href^="#"]:not([href="#"])').forEach(function (link) {
            link.addEventListener("click", function (event) {
                const target = document.querySelector(link.getAttribute("href"));
                if (!target) return;
                event.preventDefault();
                target.scrollIntoView({ behavior: reduceMotion ? "auto" : "smooth", block: "start" });
            });
        });

        document.querySelectorAll('img[loading="lazy"]').forEach(function (image) {
            if (image.complete) {
                image.classList.add("is-loaded");
            } else {
                image.addEventListener("load", function () {
                    image.classList.add("is-loaded");
                }, { once: true });
            }
        });

        const revealTargets = document.querySelectorAll(
            ".directory-card, .event-card, .memory-card, .job-card, .business-card, " +
            ".p9-card, .panel-card, .admin-panel, .ig-card, .section-card, .home-feature-card"
        );

        if (!reduceMotion && "IntersectionObserver" in window) {
            const observer = new IntersectionObserver(function (entries, instance) {
                entries.forEach(function (entry) {
                    if (entry.isIntersecting) {
                        entry.target.classList.add("is-revealed");
                        instance.unobserve(entry.target);
                    }
                });
            }, { rootMargin: "0px 0px -8% 0px", threshold: 0.08 });

            revealTargets.forEach(function (target) {
                target.classList.add("reveal-ready");
                observer.observe(target);
            });
        }

        document.querySelectorAll("[data-tab-list]").forEach(function (list) {
            list.addEventListener("click", function (event) {
                const tab = event.target.closest("[data-tab]");
                if (!tab) return;
                const panelId = tab.getAttribute("data-tab");
                list.querySelectorAll("[data-tab]").forEach(function (item) {
                    item.classList.toggle("active", item === tab);
                    item.setAttribute("aria-selected", item === tab ? "true" : "false");
                });
                document.querySelectorAll("[data-tab-panel]").forEach(function (panel) {
                    panel.hidden = panel.getAttribute("data-tab-panel") !== panelId;
                });
            });
        });

        document.querySelectorAll("form").forEach(function (form) {
            form.addEventListener("submit", function () {
                const submit = form.querySelector('[type="submit"]');
                if (!submit || submit.classList.contains("button-loading")) return;
                if (typeof form.checkValidity === "function" && !form.checkValidity()) return;
                submit.classList.add("button-loading");
                submit.setAttribute("aria-busy", "true");
            });
        });

        document.querySelectorAll("button, a").forEach(function (control) {
            if (!control.hasAttribute("aria-label") && control.classList.contains("icon-btn")) {
                control.setAttribute("aria-label", "Action");
            }
        });

        function initPrestumniSelects() {
            document.querySelectorAll("select").forEach(function (select) {
                if (select.multiple || select.dataset.psEnhanced === "1" || select.classList.contains("no-custom-select")) {
                    return;
                }
                select.dataset.psEnhanced = "1";

                const wrapper = document.createElement("div");
                wrapper.className = "ps-select";
                if (select.classList.contains("lm-batch-select")) {
                    wrapper.classList.add("is-pill");
                } else {
                    wrapper.classList.add("is-full");
                }

                select.parentNode.insertBefore(wrapper, select);
                wrapper.appendChild(select);
                select.classList.add("ps-select-native");
                select.tabIndex = -1;

                const trigger = document.createElement("button");
                trigger.type = "button";
                trigger.className = "ps-select-trigger";
                trigger.setAttribute("aria-haspopup", "listbox");
                trigger.setAttribute("aria-expanded", "false");

                const labelSpan = document.createElement("span");
                labelSpan.className = "ps-select-label";

                const caret = document.createElementNS("http://www.w3.org/2000/svg", "svg");
                caret.setAttribute("viewBox", "0 0 24 24");
                caret.setAttribute("fill", "none");
                caret.setAttribute("stroke", "currentColor");
                caret.setAttribute("stroke-width", "2.4");
                caret.setAttribute("stroke-linecap", "round");
                caret.setAttribute("stroke-linejoin", "round");
                caret.classList.add("ps-select-caret");
                const poly = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
                poly.setAttribute("points", "6 9 12 15 18 9");
                caret.appendChild(poly);

                trigger.appendChild(labelSpan);
                trigger.appendChild(caret);

                const menu = document.createElement("div");
                menu.className = "ps-select-menu";
                menu.setAttribute("role", "listbox");

                function syncFromSelect() {
                    const selectedOpt = select.options[select.selectedIndex];
                    labelSpan.textContent = selectedOpt ? selectedOpt.textContent : "";
                    menu.innerHTML = "";
                    Array.from(select.options).forEach(function (opt, idx) {
                        const item = document.createElement("button");
                        item.type = "button";
                        item.className = "ps-select-option" + (idx === select.selectedIndex ? " is-selected" : "");
                        item.setAttribute("role", "option");
                        item.setAttribute("aria-selected", idx === select.selectedIndex ? "true" : "false");
                        item.textContent = opt.textContent;
                        if (opt.disabled) {
                            item.disabled = true;
                        }
                        item.addEventListener("click", function (e) {
                            e.stopPropagation();
                            if (select.selectedIndex !== idx) {
                                select.selectedIndex = idx;
                                syncFromSelect();
                                select.dispatchEvent(new Event("change", { bubbles: true }));
                                if (typeof select.onchange === "function") {
                                    select.onchange();
                                }
                            }
                            wrapper.classList.remove("is-open");
                            trigger.setAttribute("aria-expanded", "false");
                        });
                        menu.appendChild(item);
                    });
                }

                syncFromSelect();

                trigger.addEventListener("click", function (e) {
                    e.stopPropagation();
                    const wasOpen = wrapper.classList.contains("is-open");
                    document.querySelectorAll(".ps-select.is-open").forEach(function (openEl) {
                        openEl.classList.remove("is-open");
                        const btn = openEl.querySelector(".ps-select-trigger");
                        if (btn) btn.setAttribute("aria-expanded", "false");
                    });
                    if (!wasOpen) {
                        wrapper.classList.add("is-open");
                        trigger.setAttribute("aria-expanded", "true");
                    }
                });

                wrapper.appendChild(trigger);
                wrapper.appendChild(menu);
            });
        }

        document.addEventListener("click", function () {
            document.querySelectorAll(".ps-select.is-open").forEach(function (openEl) {
                openEl.classList.remove("is-open");
                const btn = openEl.querySelector(".ps-select-trigger");
                if (btn) btn.setAttribute("aria-expanded", "false");
            });
        });

        document.addEventListener("keydown", function (e) {
            if (e.key === "Escape") {
                document.querySelectorAll(".ps-select.is-open").forEach(function (openEl) {
                    openEl.classList.remove("is-open");
                    const btn = openEl.querySelector(".ps-select-trigger");
                    if (btn) btn.setAttribute("aria-expanded", "false");
                });
            }
        });

        initPrestumniSelects();
        document.addEventListener("htmx:afterSwap", initPrestumniSelects);
    });
})();
