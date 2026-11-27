(function () {
  "use strict";

  function cookie(name) {
    const parts = document.cookie ? document.cookie.split("; ") : [];
    for (const part of parts) {
      if (part.startsWith(name + "=")) return decodeURIComponent(part.slice(name.length + 1));
    }
    return "";
  }

  const root = document.getElementById("ai-root");
  if (!root) return;
  const endpoint = root.getAttribute("data-endpoint");

  function PlainChat() {
    const box = document.createElement("div");
    box.className = "ai-chat";
    box.innerHTML =
      '<div class="ai-chat-header"><div class="ai-avatar">✦</div><div><h3>EduSphere tutor</h3><p>Chat unavailable in this browser</p></div></div>' +
      '<div class="ai-messages"><div class="ai-message assistant">For the full interactive tutor, enable JavaScript and allow the React libraries to load.</div></div>';
    return box;
  }

  if (!window.React || !window.ReactDOM) {
    root.appendChild(PlainChat());
    return;
  }

  const h = window.React.createElement;
  const useState = window.React.useState;
  const useRef = window.React.useRef;

  function Chat() {
    const [messages, setMessages] = useState([
      { role: "assistant", text: "Hello! I am your EduSphere tutor. Ask me to explain a concept, create practice questions, recommend a course, identify revision topics or plan your next steps." },
    ]);
    const [input, setInput] = useState("");
    const [busy, setBusy] = useState(false);
    const endRef = useRef(null);

    function scroll() {
      if (endRef.current) endRef.current.scrollIntoView({ behavior: "smooth", block: "nearest" });
    }

    function send(text) {
      const prompt = (text || input).trim();
      if (!prompt || busy) return;
      setMessages((items) => items.concat([{ role: "user", text: prompt }]));
      setInput("");
      setBusy(true);
      fetch(endpoint, {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "X-CSRFToken": cookie("csrftoken") },
        body: JSON.stringify({ prompt }),
      })
        .then((response) => response.json())
        .then((data) => {
          const answer = data.error || data.answer || "I could not generate a response.";
          setMessages((items) => items.concat([{ role: "assistant", text: answer }]));
          window.setTimeout(scroll, 40);
        })
        .catch(() => {
          setMessages((items) => items.concat([{ role: "assistant", text: "The tutor is temporarily unavailable. Please try again." }]));
        })
        .finally(() => setBusy(false));
    }

    const suggestions = ["Explain algebra", "Practice questions on Python", "What should I revise?", "Recommend a course"];

    return h(
      "div",
      { className: "ai-chat" },
      h(
        "div",
        { className: "ai-chat-header" },
        h("div", { className: "ai-avatar" }, "✦"),
        h("div", null, h("h3", null, "EduSphere tutor"), h("p", null, "Grounded in your learning record"))
      ),
      h(
        "div",
        { className: "ai-messages" },
        messages.map((message, index) =>
          h("div", { key: index, className: "ai-message " + message.role }, message.text)
        ),
        busy ? h("div", { className: "ai-loading" }, "Thinking…") : null,
        h("div", { ref: endRef })
      ),
      h(
        "div",
        { className: "ai-suggestion-buttons" },
        suggestions.map((item) =>
          h("button", { key: item, type: "button", className: "btn btn-ghost btn-xs", onClick: () => send(item) }, item)
        )
      ),
      h(
        "form",
        {
          className: "ai-compose",
          onSubmit: function (event) {
            event.preventDefault();
            send();
          },
        },
        h("input", {
          className: "form-control",
          value: input,
          maxLength: 1000,
          placeholder: "Ask anything about your learning…",
          "aria-label": "Message the AI tutor",
          onChange: function (event) {
            setInput(event.target.value);
          },
        }),
        h("button", { className: "btn btn-gold", type: "submit", disabled: busy }, "Send")
      )
    );
  }

  window.ReactDOM.createRoot(root).render(h(Chat));
})();
