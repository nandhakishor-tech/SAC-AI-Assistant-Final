(function () {
  "use strict";

  const TAG_NAME = "sac-chat-widget";
  const scriptUrl =
    document.currentScript && document.currentScript.src
      ? document.currentScript.src
      : document.baseURI;

  if (customElements.get(TAG_NAME)) {
    return;
  }

  class SacChatWidget extends HTMLElement {
    static get observedAttributes() {
      return ["api-url", "title", "width", "height", "timeout-ms"];
    }

    constructor() {
      super();
      this._apiUrl = "";
      this._title = "SAC AI Assistant";
      this._width = 420;
      this._height = 620;
      this._requestTimeoutMs = 25000;
      this._activeRequest = null;
      this._requestTimer = null;
      this._loadingMessage = null;
      this._shadow = this.attachShadow({ mode: "open" });
      this._render();
    }

    connectedCallback() {
      this._syncProperties();
    }

    attributeChangedCallback(name, oldValue, newValue) {
      if (oldValue === newValue) {
        return;
      }

      switch (name) {
        case "api-url":
          this.apiUrl = newValue || "";
          break;
        case "title":
          this.title = newValue || "SAC AI Assistant";
          break;
        case "width":
          this.width = newValue;
          break;
        case "height":
          this.height = newValue;
          break;
        case "timeout-ms":
          this.timeoutMs = newValue || 25000;
          break;
      }
    }

    get apiUrl() {
      return this._apiUrl;
    }

    set apiUrl(value) {
      this._apiUrl = String(value || "").trim();
    }

    get title() {
      return this._title;
    }

    set title(value) {
      this._title = String(value || "SAC AI Assistant");
      if (this._titleElement) {
        this._titleElement.textContent = this._title;
      }
    }

    get width() {
      return this._width;
    }

    set width(value) {
      this._width = this._toPositiveInteger(value, "width");
      this.style.width = `${this._width}px`;
    }

    get height() {
      return this._height;
    }

    set height(value) {
      this._height = this._toPositiveInteger(value, "height");
      this.style.height = `${this._height}px`;
    }

    get timeoutMs() {
      return this._requestTimeoutMs;
    }

    set timeoutMs(value) {
      this._requestTimeoutMs = this._toPositiveInteger(
        value,
        "timeoutMs",
        1000,
        120000
      );
    }

    _toPositiveInteger(value, propertyName, min = 1, max = 2000) {
      const number = Number(value);
      if (!Number.isInteger(number) || number < min || number > max) {
        throw new TypeError(
          `${propertyName} must be an integer from ${min} to ${max}.`
        );
      }
      return number;
    }

    _syncProperties() {
      if (this.hasAttribute("api-url")) {
        this.apiUrl = this.getAttribute("api-url");
      }
      if (this.hasAttribute("title")) {
        this.title = this.getAttribute("title");
      }
      if (this.hasAttribute("width")) {
        this.width = this.getAttribute("width");
      } else {
        this.style.width = `${this._width}px`;
      }
      if (this.hasAttribute("height")) {
        this.height = this.getAttribute("height");
      } else {
        this.style.height = `${this._height}px`;
      }
      if (this.hasAttribute("timeout-ms")) {
        this.timeoutMs = this.getAttribute("timeout-ms");
      }
      this._titleElement.textContent = this._title;
    }

    _render() {
      const stylesheet = document.createElement("link");
      stylesheet.rel = "stylesheet";
      stylesheet.href = new URL("styles.css", scriptUrl).href;
      this._shadow.appendChild(stylesheet);

      const shell = document.createElement("div");
      shell.className = "shell";
      shell.innerHTML = `
        <header class="header">
          <div class="heading">
            <p class="eyebrow">SAP ANALYTICS CLOUD</p>
            <h1 class="title"></h1>
          </div>
          <button class="clear-button" type="button" aria-label="Clear chat">Clear chat</button>
        </header>
        <main class="conversation" role="log" aria-live="polite" aria-relevant="additions">
          <div class="messages"></div>
        </main>
        <div class="status" role="status" aria-live="polite"></div>
        <form class="composer">
          <label class="visually-hidden" for="message-input">Ask a question</label>
          <input
            id="message-input"
            class="message-input"
            type="text"
            maxlength="2000"
            autocomplete="off"
            placeholder="Ask about stories or models..."
          />
          <button class="send-button" type="submit">Send</button>
        </form>
        <p class="privacy-note">Only ask questions you're authorized to share.</p>
      `;
      this._shadow.appendChild(shell);

      this._titleElement = shell.querySelector(".title");
      this._conversation = shell.querySelector(".conversation");
      this._messages = shell.querySelector(".messages");
      this._status = shell.querySelector(".status");
      this._input = shell.querySelector(".message-input");
      this._sendButton = shell.querySelector(".send-button");
      this._clearButton = shell.querySelector(".clear-button");
      this._form = shell.querySelector(".composer");

      this._clearButton.addEventListener("click", () => this.clearChat());
      this._form.addEventListener("submit", (event) => {
        event.preventDefault();
        this._sendMessage();
      });

      this._appendMessage(
        "assistant",
        "Hello! Ask me about stories or models in SAP Analytics Cloud."
      );
      this._titleElement.textContent = this._title;
    }

    _appendMessage(role, text, isError) {
      const message = document.createElement("article");
      message.className = `message message-${role}${isError ? " message-error" : ""}`;

      const speaker = document.createElement("p");
      speaker.className = "speaker";
      speaker.textContent = role === "user" ? "You" : "Assistant";

      const bubble = document.createElement("div");
      bubble.className = "bubble";
      bubble.textContent = text;

      message.append(speaker, bubble);
      this._messages.appendChild(message);
      this._conversation.scrollTop = this._conversation.scrollHeight;
      return message;
    }

    _setStatus(message) {
      this._status.textContent = message;
    }

    _setBusy(isBusy) {
      this._input.disabled = isBusy;
      this._sendButton.disabled = false;
      this._sendButton.textContent = isBusy ? "Cancel" : "Send";
      this._sendButton.setAttribute(
        "aria-label",
        isBusy ? "Cancel request" : "Send message"
      );
      this._input.setAttribute("aria-busy", String(isBusy));
    }

    _addLoadingMessage() {
      const message = document.createElement("article");
      message.className = "message message-assistant loading-message";
      message.setAttribute("aria-label", "Assistant is responding");

      const speaker = document.createElement("p");
      speaker.className = "speaker";
      speaker.textContent = "Assistant";

      const bubble = document.createElement("div");
      bubble.className = "bubble loading-bubble";
      bubble.innerHTML = '<span></span><span></span><span></span>';
      message.append(speaker, bubble);
      this._messages.appendChild(message);
      this._conversation.scrollTop = this._conversation.scrollHeight;
      this._loadingMessage = message;
      return message;
    }

    _clearRequestTimer() {
      if (this._requestTimer !== null) {
        window.clearTimeout(this._requestTimer);
        this._requestTimer = null;
      }
    }

    _removeLoadingMessage() {
      if (this._loadingMessage) {
        this._loadingMessage.remove();
        this._loadingMessage = null;
      }
    }

    _cancelRequest() {
      const controller = this._activeRequest;
      if (!controller) {
        return;
      }
      this._activeRequest = null;
      this._clearRequestTimer();
      this._removeLoadingMessage();
      controller.abort();
      this._setBusy(false);
      this._setStatus("");
      this._input.focus();
    }

    _chatEndpoint() {
      if (!this._apiUrl) {
        throw new Error("Set apiUrl to the Flask backend base URL first.");
      }

      const endpoint = new URL(`${this._apiUrl.replace(/\/+$/, "")}/chat`);
      const localHosts = ["localhost", "127.0.0.1", "::1"];
      if (
        endpoint.protocol !== "https:" &&
        !(endpoint.protocol === "http:" && localHosts.includes(endpoint.hostname))
      ) {
        throw new Error("The backend must use HTTPS outside local development.");
      }
      return endpoint.href;
    }

    async _sendMessage() {
      if (this._activeRequest) {
        this._cancelRequest();
        return;
      }

      const message = this._input.value.trim();
      if (!message) {
        return;
      }

      this._input.value = "";
      this._appendMessage("user", message, false);
      this._setStatus("Sending your question...");
      this._setBusy(true);

      const controller = new AbortController();
      this._addLoadingMessage();
      this._activeRequest = controller;
      this._requestTimer = window.setTimeout(() => {
        controller.abort(new DOMException("Request timed out", "TimeoutError"));
      }, this._requestTimeoutMs);

      try {
        const response = await fetch(this._chatEndpoint(), {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ message }),
          signal: controller.signal,
        });

        let result;
        try {
          result = await response.json();
        } catch {
          throw new Error("The backend returned an invalid response.");
        }

        if (
          !response.ok ||
          !result ||
          result.status !== "success" ||
          typeof result.reply !== "string"
        ) {
          const errorMessage =
            result &&
            typeof result.message === "string" &&
            result.message.trim()
              ? result.message.trim()
              : `The backend request failed (HTTP ${response.status}).`;
          throw new Error(errorMessage);
        }

        this._removeLoadingMessage();
        this._appendMessage("assistant", result.reply, false);
        this._setStatus("");
      } catch (error) {
        const isTimeout =
          controller.signal.reason &&
          controller.signal.reason.name === "TimeoutError";
        if (controller.signal.aborted && !isTimeout) {
          return;
        }

        this._removeLoadingMessage();
        const detail = isTimeout
          ? "The request timed out. Please try again or use a shorter question."
          : error instanceof TypeError
            ? "Unable to connect. Check the backend URL and network, then try again."
            : error.message;
        this._appendMessage("assistant", detail, true);
        this._setStatus("Your question could not be sent.");
      } finally {
        if (this._activeRequest === controller) {
          this._clearRequestTimer();
          this._removeLoadingMessage();
          this._activeRequest = null;
          this._setBusy(false);
          this._input.focus();
        }
      }
    }

    clearChat() {
      this._cancelRequest();
      this._messages.replaceChildren();
      this._appendMessage(
        "assistant",
        "Hello! Ask me about stories or models in SAP Analytics Cloud."
      );
      this._input.value = "";
      this._input.focus();
    }
  }

  customElements.define(TAG_NAME, SacChatWidget);
})();
