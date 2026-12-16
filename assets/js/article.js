/* Article reading enhancements: progress bar, active TOC, image lightbox, citation copy */
(function () {
  "use strict";

  // 1. Reading progress bar
  const progressFill = document.getElementById("reading-progress-fill");
  function updateProgress() {
    if (!progressFill) return;
    const scrollTop = window.scrollY;
    const docHeight = document.documentElement.scrollHeight - window.innerHeight;
    const pct = docHeight > 0 ? Math.min(100, Math.max(0, (scrollTop / docHeight) * 100)) : 0;
    progressFill.style.width = pct.toFixed(1) + "%";
  }
  window.addEventListener("scroll", updateProgress, { passive: true });
  updateProgress();

  // 2. Highlight active TOC section
  const tocLinks = Array.from(document.querySelectorAll(".toc-list a[href^='#']"));
  if (tocLinks.length > 0 && "IntersectionObserver" in window) {
    const headings = tocLinks
      .map((a) => document.getElementById(a.getAttribute("href").slice(1)))
      .filter(Boolean);

    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            tocLinks.forEach((l) => l.classList.remove("is-active"));
            const active = tocLinks.find((l) => l.getAttribute("href") === "#" + entry.target.id);
            if (active) active.classList.add("is-active");
          }
        });
      },
      { rootMargin: "-15% 0px -70% 0px" }
    );
    headings.forEach((h) => observer.observe(h));
  }

  // 3. Lightbox for figures (images and inline SVGs)
  const lightbox = document.getElementById("lightbox");
  const lightboxContent = document.getElementById("lightbox-content");
  const lightboxCaption = document.getElementById("lightbox-caption");
  const lightboxClose = document.getElementById("lightbox-close");
  const lightboxZoomIn = document.getElementById("lightbox-zoom-in");
  const lightboxZoomOut = document.getElementById("lightbox-zoom-out");
  let currentScale = 1;

  function applyScale() {
    if (!lightboxContent) return;
    const target = lightboxContent.firstElementChild;
    if (target) {
      target.style.transform = "scale(" + currentScale + ")";
    }
  }

  function closeLightbox() {
    if (!lightbox) return;
    lightbox.classList.remove("is-open");
    lightbox.setAttribute("aria-hidden", "true");
    if (lightboxContent) lightboxContent.innerHTML = "";
    currentScale = 1;
  }

  if (lightbox) {
    document.querySelectorAll(".figure-zoom-wrap").forEach((wrap) => {
      wrap.addEventListener("click", () => {
        const media = wrap.querySelector("img, svg");
        if (!media || !lightboxContent) return;
        lightboxContent.innerHTML = "";
        const clone = media.cloneNode(true);
        clone.removeAttribute("style");
        lightboxContent.appendChild(clone);

        const fig = wrap.closest("figure");
        const cap = fig ? fig.querySelector("figcaption") : null;
        if (lightboxCaption) {
          lightboxCaption.textContent = cap ? cap.textContent.trim() : "";
        }
        currentScale = 1;
        applyScale();
        lightbox.classList.add("is-open");
        lightbox.setAttribute("aria-hidden", "false");
      });
    });

    lightbox.addEventListener("click", (e) => {
      if (e.target === lightbox) closeLightbox();
    });
    if (lightboxClose) lightboxClose.addEventListener("click", closeLightbox);
    if (lightboxZoomIn) {
      lightboxZoomIn.addEventListener("click", () => {
        currentScale = Math.min(2.5, currentScale + 0.3);
        applyScale();
      });
    }
    if (lightboxZoomOut) {
      lightboxZoomOut.addEventListener("click", () => {
        currentScale = Math.max(0.7, currentScale - 0.3);
        applyScale();
      });
    }
    document.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && lightbox.classList.contains("is-open")) {
        closeLightbox();
      }
    });
  }

  // 4. Citation copy buttons
  const citeBox = document.getElementById("citation-box");
  const feedback = document.getElementById("copy-feedback");
  if (citeBox) {
    citeBox.querySelectorAll("[data-copy-format]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const fmt = btn.getAttribute("data-copy-format");
        const text =
          fmt === "bibtex"
            ? citeBox.getAttribute("data-bibtex")
            : citeBox.getAttribute("data-apa");
        if (!text) return;

        if (navigator.clipboard && navigator.clipboard.writeText) {
          navigator.clipboard.writeText(text).then(showCopied, fallbackCopy(text));
        } else {
          fallbackCopy(text)();
        }

        function showCopied() {
          if (!feedback) return;
          feedback.textContent =
            fmt === "bibtex" ? "Đã sao chép BibTeX!" : "Đã sao chép trích dẫn APA!";
          feedback.hidden = false;
          setTimeout(() => {
            feedback.hidden = true;
          }, 2500);
        }

        function fallbackCopy(val) {
          return function () {
            const ta = document.createElement("textarea");
            ta.value = val;
            ta.style.position = "fixed";
            ta.style.opacity = "0";
            document.body.appendChild(ta);
            ta.select();
            try {
              document.execCommand("copy");
              showCopied();
            } finally {
              document.body.removeChild(ta);
            }
          };
        }
      });
    });
  }
})();
