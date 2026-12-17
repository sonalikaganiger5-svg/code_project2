document.addEventListener("submit", (event) => {
  const form = event.target.closest("[data-confirm]");
  if (form && !window.confirm(form.dataset.confirm)) {
    event.preventDefault();
  }
});

document.querySelectorAll("[data-profile-avatar]").forEach((image) => {
  const showFallback = () => {
    image.hidden = true;
    const fallback = image.nextElementSibling;
    if (fallback?.hasAttribute("data-avatar-fallback")) {
      fallback.hidden = false;
    }
  };

  image.addEventListener("error", showFallback);
  if (image.complete && image.naturalWidth === 0) {
    showFallback();
  }
});

document.querySelectorAll("[data-post-image]").forEach((image) => {
  const showFallback = () => {
    image.hidden = true;
    const fallback = image.nextElementSibling;
    if (fallback?.hasAttribute("data-post-image-fallback")) {
      fallback.hidden = false;
    }
  };

  image.addEventListener("error", showFallback);
  if (image.complete && image.naturalWidth === 0) {
    showFallback();
  }
});

document.querySelectorAll("[data-image-form]").forEach((form) => {
  const input = form.querySelector('input[type="file"]');
  const preview = form.querySelector("[data-image-preview]");
  const image = form.querySelector("[data-image-preview-img]");
  const remove = form.querySelector("[data-remove-image]");

  if (!input || !preview || !image || !remove) return;

  let previewUrl = null;
  input.addEventListener("change", () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    const file = input.files[0];
    if (!file) {
      preview.hidden = true;
      image.removeAttribute("src");
      previewUrl = null;
      return;
    }

    if (!file.type.startsWith("image/")) {
      input.value = "";
      preview.hidden = true;
      image.removeAttribute("src");
      previewUrl = null;
      return;
    }

    previewUrl = URL.createObjectURL(file);
    image.src = previewUrl;
    preview.hidden = false;
  });

  remove.addEventListener("click", () => {
    if (previewUrl) URL.revokeObjectURL(previewUrl);
    previewUrl = null;
    input.value = "";
    image.removeAttribute("src");
    preview.hidden = true;
    input.focus();
  });
});
