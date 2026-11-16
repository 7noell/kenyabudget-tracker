// Dark / Light mode toggle for KenyaBudget Tracker.
// Preference is remembered in-browser for the session (in-memory + localStorage).
(function () {
    const root = document.documentElement;
    const toggleBtn = document.getElementById("themeToggle");
    const icon = document.getElementById("themeIcon");

    function applyTheme(theme) {
        root.setAttribute("data-bs-theme", theme);
        if (icon) {
            icon.className = theme === "dark" ? "bi bi-sun-fill" : "bi bi-moon-stars-fill";
        }
    }

    // Restore saved preference, if any.
    const saved = localStorage.getItem("kb-theme");
    if (saved) {
        applyTheme(saved);
    }

    if (toggleBtn) {
        toggleBtn.addEventListener("click", function () {
            const current = root.getAttribute("data-bs-theme") === "dark" ? "dark" : "light";
            const next = current === "dark" ? "light" : "dark";
            applyTheme(next);
            localStorage.setItem("kb-theme", next);

            // Small spin/pop for tactile feedback on the toggle itself.
            toggleBtn.classList.remove("kb-spin");
            void toggleBtn.offsetWidth; // restart animation if clicked rapidly
            toggleBtn.classList.add("kb-spin");
            setTimeout(() => toggleBtn.classList.remove("kb-spin"), 350);
        });
    }
})();
