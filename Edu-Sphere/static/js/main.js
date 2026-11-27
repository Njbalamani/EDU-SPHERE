(function () {
  "use strict";

  function getCookie(name) {
    const parts = document.cookie ? document.cookie.split("; ") : [];
    for (const part of parts) {
      if (part.startsWith(name + "=")) return decodeURIComponent(part.slice(name.length + 1));
    }
    return "";
  }

  function postForm(url, data) {
    const body = new URLSearchParams();
    Object.keys(data).forEach((key) => body.append(key, data[key]));
    return fetch(url, {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "X-CSRFToken": getCookie("csrftoken"),
        "X-Requested-With": "XMLHttpRequest",
        "Content-Type": "application/x-www-form-urlencoded;charset=UTF-8",
      },
      body,
    });
  }

  const toggle = document.getElementById("navToggle");
  const nav = document.getElementById("mainNav");
  if (toggle && nav) {
    toggle.addEventListener("click", function () {
      const open = nav.classList.toggle("open");
      toggle.setAttribute("aria-expanded", String(open));
    });
  }

  function reveal(element) {
    if (window.gsap) {
      window.gsap.fromTo(
        element,
        { opacity: 0, y: 26, filter: "blur(6px)" },
        { opacity: 1, y: 0, filter: "blur(0px)", duration: 0.75, ease: "power3.out" }
      );
    } else {
      element.style.opacity = "1";
    }
  }

  const animated = document.querySelectorAll("[data-animate]");
  if ("IntersectionObserver" in window) {
    const observer = new IntersectionObserver(
      (entries) => {
        entries.forEach((entry) => {
          if (entry.isIntersecting) {
            reveal(entry.target);
            observer.unobserve(entry.target);
          }
        });
      },
      { threshold: 0.12 }
    );
    animated.forEach((element) => observer.observe(element));
  } else {
    animated.forEach(reveal);
  }

  if (window.gsap && document.querySelector(".hero")) {
    window.gsap.from(".hero-copy", { opacity: 0, x: -28, duration: 0.9, ease: "power3.out" });
    window.gsap.from(".hero-visual", { opacity: 0, scale: 0.92, duration: 1.1, ease: "power2.out" });
  }

  document.querySelectorAll("[data-counter]").forEach((node) => {
    const target = Number(node.getAttribute("data-counter")) || 0;
    let current = 0;
    const step = Math.max(1, Math.ceil(target / 40));
    const timer = window.setInterval(() => {
      current = Math.min(target, current + step);
      node.textContent = String(current);
      if (current >= target) window.clearInterval(timer);
    }, 24);
  });

  function readJSON(id) {
    const node = document.getElementById(id);
    if (!node) return null;
    try {
      return JSON.parse(node.textContent);
    } catch (error) {
      return null;
    }
  }

  function chart(id, config) {
    const canvas = document.getElementById(id);
    if (!canvas || !config) return;
    if (!window.Chart) {
      canvas.replaceWith(document.createTextNode("Chart rendering requires Chart.js."));
      return;
    }
    new window.Chart(canvas.getContext("2d"), config);
  }

  const palette = ["#d9b46a", "#79d7d1", "#aab6ff", "#e9a06b", "#d8e0ea"];
  const baseOptions = {
    responsive: true,
    maintainAspectRatio: false,
    plugins: { legend: { labels: { color: "#d8e0ea", font: { family: "Manrope", size: 11 } } } },
    scales: {
      x: { ticks: { color: "#96a1b8" }, grid: { color: "rgba(255,255,255,0.05)" } },
      y: { ticks: { color: "#96a1b8", beginAtZero: true }, grid: { color: "rgba(255,255,255,0.05)" } },
    },
  };

  const weekly = readJSON("weekly-data");
  if (weekly) {
    chart("weeklyChart", {
      type: "bar",
      data: {
        labels: weekly.map((item) => item.label),
        datasets: [{ label: "Learning actions", data: weekly.map((item) => item.count), backgroundColor: palette[0], borderRadius: 8 }],
      },
      options: baseOptions,
    });
  }

  const mastery = readJSON("mastery-data");
  if (mastery && mastery.length) {
    chart("masteryChart", {
      type: "bar",
      data: {
        labels: mastery.map((item) => item.topic),
        datasets: [{ label: "Mastery %", data: mastery.map((item) => item.score), backgroundColor: palette[1], borderRadius: 8 }],
      },
      options: Object.assign({}, baseOptions, { indexAxis: "y" }),
    });
  }

  const engagement = readJSON("engagement-data");
  if (engagement) {
    chart("engagementChart", {
      type: "bar",
      data: {
        labels: engagement.map((item) => item.label),
        datasets: [{ label: "Learners", data: engagement.map((item) => item.count), backgroundColor: palette[2], borderRadius: 8 }],
      },
      options: baseOptions,
    });
  }

  const roles = readJSON("roles-data");
  if (roles) {
    chart("rolesChart", {
      type: "doughnut",
      data: { labels: roles.map((item) => item.role), datasets: [{ data: roles.map((item) => item.count), backgroundColor: palette }] },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { labels: { color: "#d8e0ea" } } } },
    });
  }

  const courses = readJSON("courses-data");
  if (courses) {
    chart("coursesChart", {
      type: "doughnut",
      data: { labels: courses.map((item) => item.status), datasets: [{ data: courses.map((item) => item.count), backgroundColor: [palette[1], palette[0], palette[3]] }] },
      options: { responsive: true, maintainAspectRatio: false, plugins: { legend: { labels: { color: "#d8e0ea" } } } },
    });
  }

  function initParticles() {
    const canvas = document.getElementById("hero-canvas");
    if (!canvas || !window.THREE) return;
    try {
      const scene = new window.THREE.Scene();
      const camera = new window.THREE.PerspectiveCamera(60, window.innerWidth / window.innerHeight, 1, 1000);
      camera.position.z = 340;
      const renderer = new window.THREE.WebGLRenderer({ canvas, alpha: true, antialias: true });
      renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2));
      renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);

      const count = 420;
      const positions = new Float32Array(count * 3);
      for (let i = 0; i < count; i += 1) {
        positions[i * 3] = (Math.random() - 0.5) * 900;
        positions[i * 3 + 1] = (Math.random() - 0.5) * 620;
        positions[i * 3 + 2] = (Math.random() - 0.5) * 500;
      }
      const geometry = new window.THREE.BufferGeometry();
      geometry.setAttribute("position", new window.THREE.BufferAttribute(positions, 3));
      const material = new window.THREE.PointsMaterial({ color: 0xd9b46a, size: 2.1, transparent: true, opacity: 0.72 });
      const points = new window.THREE.Points(geometry, material);
      scene.add(points);

      let mouseX = 0;
      let mouseY = 0;
      window.addEventListener("mousemove", function (event) {
        mouseX = (event.clientX / window.innerWidth - 0.5) * 24;
        mouseY = (event.clientY / window.innerHeight - 0.5) * 18;
      });
      window.addEventListener("resize", function () {
        camera.aspect = canvas.clientWidth / canvas.clientHeight;
        camera.updateProjectionMatrix();
        renderer.setSize(canvas.clientWidth, canvas.clientHeight, false);
      });
      function animate() {
        points.rotation.y += 0.0006;
        points.rotation.x += 0.0002;
        camera.position.x += (mouseX - camera.position.x) * 0.02;
        camera.position.y += (-mouseY - camera.position.y) * 0.02;
        renderer.render(scene, camera);
        window.requestAnimationFrame(animate);
      }
      animate();
    } catch (error) {
      canvas.style.display = "none";
    }
  }
  initParticles();

  function refreshUnread() {
    if (!document.getElementById("unreadBadge")) return;
    fetch("/notifications/unread/", { credentials: "same-origin" })
      .then((response) => (response.ok ? response.json() : null))
      .then((data) => {
        const badge = document.getElementById("unreadBadge");
        if (!badge || !data) return;
        badge.textContent = String(data.unread);
        badge.hidden = data.unread === 0;
      })
      .catch(() => {});
  }
  refreshUnread();
  window.setInterval(refreshUnread, 60000);

  const video = document.getElementById("lessonVideo");
  if (video) {
    let lastSaved = 0;
    video.addEventListener("loadedmetadata", function () {
      const stored = Number(video.dataset.position || 0);
      if (stored > 0 && stored < video.duration - 5) video.currentTime = stored;
    });
    video.addEventListener("timeupdate", function () {
      const now = Math.floor(video.currentTime);
      if (now - lastSaved >= 30) {
        lastSaved = now;
        const url = "/courses/lesson/" + video.dataset.lessonId + "/progress/";
        postForm(url, { watched_seconds: now, position: now, completed: false }).catch(() => {});
      }
    });
  }

  const completeButton = document.getElementById("completeLesson");
  if (completeButton) {
    completeButton.addEventListener("click", function () {
      const duration = video ? Number(video.dataset.duration || 0) * 60 : 0;
      const position = video ? Math.floor(video.currentTime) : duration;
      postForm("/courses/lesson/" + completeButton.dataset.lessonId + "/progress/", {
        watched_seconds: position,
        position: position,
        completed: true,
      })
        .then((response) => response.json())
        .then((data) => {
          const message = document.getElementById("progressMessage");
          if (message) message.textContent = "Lesson complete. Course progress: " + data.course_progress + "%";
          completeButton.textContent = "Completed ✓";
          completeButton.disabled = true;
        })
        .catch(() => {});
    });
  }

  document.querySelectorAll("form").forEach((form) => {
    if (form.dataset.noConfirm === "true") return;
    if (form.querySelector('button[type="submit"]') && /(publish|logout)/.test(form.action)) {
      form.addEventListener("submit", function (event) {
        if (!window.confirm("Are you sure you want to continue?")) event.preventDefault();
      });
    }
  });
})();
