(function () {
  "use strict";
  const timer = document.getElementById("examTimer");
  const form = document.getElementById("examForm");
  if (!timer || !form) return;

  let remaining = Number(timer.dataset.seconds || 0);
  const update = function () {
    const minutes = Math.floor(remaining / 60);
    const seconds = remaining % 60;
    timer.textContent = String(minutes).padStart(2, "0") + ":" + String(seconds).padStart(2, "0");
    if (remaining <= 60) timer.parentElement.classList.add("urgent");
    if (remaining <= 0) {
      form.submit();
      return;
    }
    remaining -= 1;
  };
  update();
  window.setInterval(update, 1000);
})();
