// interactions.js
// Small, dependency-free animation helpers for KenyaBudget Tracker.
// Everything here is progressive enhancement: if JS fails to run for any
// reason, the page still works — it just won't animate.
(function () {
    "use strict";

    const prefersReducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

    document.addEventListener("DOMContentLoaded", () => {
        initNavPill();
        initRipples();
        initReveal();
        initCountUp();
        initProgressFill();
        initDeleteAnimations();
        initAutoDismissAlerts();
    });

    // -------------------------------------------------------------------
    // 1. Morphing nav pill — glides behind whichever primary nav link is
    //    active, and previews under whatever you're hovering.
    // -------------------------------------------------------------------
    function initNavPill() {
        const nav = document.getElementById("primaryNav");
        const pill = document.getElementById("navPill");
        if (!nav || !pill) return;

        const links = Array.from(nav.querySelectorAll(".nav-link"));

        function movePillTo(link) {
            if (!link) {
                pill.classList.remove("is-visible");
                return;
            }
            const navRect = nav.getBoundingClientRect();
            const linkRect = link.getBoundingClientRect();
            pill.style.width = `${linkRect.width}px`;
            pill.style.transform = `translateX(${linkRect.left - navRect.left}px)`;
            pill.classList.add("is-visible");
        }

        function activeLink() {
            return links.find((l) => l.classList.contains("active"));
        }

        // Position on load without animating the very first placement.
        const initial = activeLink();
        if (initial) {
            pill.style.transition = "none";
            movePillTo(initial);
            // Force a reflow, then restore transitions for subsequent moves.
            void pill.offsetWidth;
            pill.style.transition = "";
        }

        links.forEach((link) => {
            link.addEventListener("mouseenter", () => movePillTo(link));
        });

        nav.addEventListener("mouseleave", () => movePillTo(activeLink()));

        window.addEventListener("resize", () => movePillTo(activeLink()));
    }

    // -------------------------------------------------------------------
    // 2. Ripple feedback on buttons — a small expanding circle from the
    //    click point, purely cosmetic tactile feedback.
    // -------------------------------------------------------------------
    function initRipples() {
        if (prefersReducedMotion) return;

        document.addEventListener("click", (event) => {
            const btn = event.target.closest(".btn");
            if (!btn) return;

            const rect = btn.getBoundingClientRect();
            const size = Math.max(rect.width, rect.height);
            const ripple = document.createElement("span");
            ripple.className = "kb-ripple";
            ripple.style.width = ripple.style.height = `${size}px`;
            ripple.style.left = `${event.clientX - rect.left - size / 2}px`;
            ripple.style.top = `${event.clientY - rect.top - size / 2}px`;

            btn.appendChild(ripple);
            ripple.addEventListener("animationend", () => ripple.remove());
        });
    }

    // -------------------------------------------------------------------
    // 3. Staggered reveal — anything marked .kb-reveal fades/slides in,
    //    with each item in a group slightly delayed after the last.
    // -------------------------------------------------------------------
    function initReveal() {
        const groups = document.querySelectorAll("[data-reveal-group]");
        groups.forEach((group) => {
            const items = group.querySelectorAll(".kb-reveal");
            items.forEach((item, index) => {
                item.style.animationDelay = prefersReducedMotion ? "0s" : `${index * 60}ms`;
                // Small delay before adding the class so the initial hidden
                // state actually paints first (otherwise the transition can
                // get skipped by the browser).
                requestAnimationFrame(() => {
                    requestAnimationFrame(() => item.classList.add("kb-in"));
                });
            });
        });
    }

    // -------------------------------------------------------------------
    // 4. Count-up numbers — dashboard stat values animate from 0 to their
    //    real value. data-count holds the raw number; data-count-type is
    //    "currency" (default, formatted like the |kes filter) or "int".
    // -------------------------------------------------------------------
    function initCountUp() {
        const targets = document.querySelectorAll("[data-count]");
        targets.forEach((el) => {
            const target = parseFloat(el.getAttribute("data-count"));
            if (Number.isNaN(target)) return;

            const type = el.getAttribute("data-count-type") || "currency";
            const duration = prefersReducedMotion ? 0 : 900;
            const start = performance.now();

            function format(value) {
                if (type === "int") {
                    return Math.round(value).toLocaleString("en-KE");
                }
                return `KES ${value.toLocaleString("en-KE", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
            }

            if (duration === 0) {
                el.textContent = format(target);
                return;
            }

            function tick(now) {
                const progress = Math.min((now - start) / duration, 1);
                // Ease-out cubic, matches the CSS easing feel
                const eased = 1 - Math.pow(1 - progress, 3);
                el.textContent = format(target * eased);
                if (progress < 1) {
                    requestAnimationFrame(tick);
                }
            }
            requestAnimationFrame(tick);
        });
    }

    // -------------------------------------------------------------------
    // 5. Progress bar fill — bars start at width 0 (set in the template)
    //    and animate to their real value via data-target-width.
    // -------------------------------------------------------------------
    function initProgressFill() {
        const bars = document.querySelectorAll(".progress-bar[data-target-width]");
        bars.forEach((bar, index) => {
            const target = bar.getAttribute("data-target-width");
            const delay = prefersReducedMotion ? 0 : 150 + index * 80;
            setTimeout(() => {
                bar.style.width = `${target}%`;
            }, delay);
        });
    }

    // -------------------------------------------------------------------
    // 6. Smooth delete — intercept delete forms, play an exit animation
    //    on the row/card, then submit for real once it's finished.
    // -------------------------------------------------------------------
    function initDeleteAnimations() {
        document.querySelectorAll(".kb-delete-form").forEach((form) => {
            form.addEventListener("submit", (event) => {
                // Always intercept first — this form's confirmation lives in
                // data-confirm rather than an inline onsubmit, so there's a
                // single source of truth and no risk of a cancelled confirm
                // still resulting in the animate-then-submit path firing.
                event.preventDefault();

                const confirmMsg = form.getAttribute("data-confirm");
                if (confirmMsg && !window.confirm(confirmMsg)) {
                    return; // user cancelled — do nothing further
                }

                const target = form.closest("tr") || form.closest(".kb-delete-target");
                if (!target || prefersReducedMotion) {
                    form.submit();
                    return;
                }

                target.classList.add("kb-exiting");
                target.addEventListener(
                    "animationend",
                    () => form.submit(),
                    { once: true }
                );
            });
        });
    }

    // -------------------------------------------------------------------
    // 7. Auto-dismiss flash messages after a few seconds, using
    //    Bootstrap's own Alert component so the fade-out stays consistent
    //    with manual dismissal via the close button.
    // -------------------------------------------------------------------
    function initAutoDismissAlerts() {
        if (!window.bootstrap) return;
        document.querySelectorAll(".alert").forEach((alertEl) => {
            setTimeout(() => {
                const instance = window.bootstrap.Alert.getOrCreateInstance(alertEl);
                if (document.body.contains(alertEl)) {
                    instance.close();
                }
            }, 6000);
        });
    }
})();
