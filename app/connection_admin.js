"use strict";
const $ = selector => document.querySelector(selector);
let csrf = sessionStorage.getItem("connectionCsrf") || "";
function status(text, tone = "info") {
  $("#status").dataset.tone = tone;
  $("#status").textContent = text;
}

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text !== undefined) node.textContent = text;
  if (className) node.className = className;
  return node;
}
async function api(path, {method = "GET", body, revision, key} = {}) {
  const headers = {"Content-Type": "application/json"};
  if (method !== "GET") headers["X-CSRF-Token"] = csrf;
  if (revision !== undefined) headers["If-Match"] = String(revision);
  if (key) headers["Idempotency-Key"] = key;
  const response = await fetch(path, {method, headers, body: body === undefined ? undefined : JSON.stringify(body)});
  const data = await response.json();
  if (!response.ok) throw new Error(data.error?.message || "Could not finish the request.");
  return data;
}
const schemas = {
  telegram: [["bootstrapUserId", "Your Telegram user ID"], ["botToken", "Bot token from BotFather", true]],
  slack: [["bootstrapUserId", "Your Slack member ID"], ["clientId", "App client ID", true], ["clientSecret", "App client secret", true], ["signingSecret", "App signing secret", true]],
  whatsapp: [["bootstrapUserId", "Your WhatsApp number with country code (digits only)"], ["businessAccountId", "WhatsApp business account ID"], ["phoneNumberId", "Business phone number ID"], ["apiVersion", "Supported Graph API version (for example vNN.0)"], ["accessToken", "System user access token", true], ["appSecret", "Meta app secret", true], ["verifyToken", "Webhook verification code (choose your own)", true], ["templateName", "Approved reminder template name (optional)", false, true], ["templateLanguage", "Template language code, such as en_US (optional)", false, true]]
};
function fields() {
  const provider = $("#create-form").elements.provider.value;
  $("#fields").replaceChildren();
  for (const [name, label, secret, optional] of schemas[provider]) {
    const wrapper = document.createElement("label"), input = document.createElement("input");
    wrapper.textContent = label; input.name = name; input.required = !optional;
    input.type = secret ? "password" : "text"; input.autocomplete = "off";
    wrapper.append(input); $("#fields").append(wrapper);
  }
}
function onSubmit(form, submit) {
  form.onsubmit = async event => {
    event.preventDefault();
    if (form.ariaBusy === "true") return;
    form.ariaBusy = "true";
    const control = form.querySelector("button");
    control.ariaDisabled = "true";
    try { await submit(new FormData(form)); }
    catch (error) { status(error.message, "error"); }
    finally { form.ariaBusy = null; control.ariaDisabled = null; }
  };
}

function button(label, action, primary = false) {
  const node = element("button", label, primary ? "" : "secondary");
  node.type = "button";
  node.onclick = async () => {
    if (node.ariaDisabled === "true") return;
    node.ariaDisabled = "true";
    try { await action(); }
    catch (error) { status(error.message, "error"); }
    finally { node.ariaDisabled = null; }
  };
  return node;
}
const providerNames = {telegram: "Telegram", slack: "Slack", whatsapp: "WhatsApp"};
const setupStates = {
  ready: "Ready",
  unconfigured: "Check credentials",
  awaiting_installation: "Install in Slack",
  awaiting_inbound_verification: "Waiting for your first message",
  degraded: "Needs attention",
};

function setupInstructions(row, path) {
  const panel = element("div", undefined, "instructions");
  panel.id = "setup-" + row.id;
  panel.hidden = true;
  const trigger = button("Setup instructions", async () => {
    if (!panel.hasChildNodes()) {
      if (row.provider === "telegram") {
        panel.append(element("p", "Telegram uses polling. Check the bot credentials, then send a private message to the bot from your Telegram account."));
      } else {
        const data = await api(path + "/instructions");
        const fields = row.provider === "slack"
          ? [["Webhook URL", data.webhookUrl], ["OAuth redirect URL", data.oauthRedirectUrl]]
          : [["Webhook URL", data.webhookUrl]];
        for (const [name, value] of fields) {
          const label = element("label", name), input = element("input");
          input.readOnly = true;
          input.value = value;
          input.onfocus = () => input.select();
          label.append(input);
          panel.append(label);
        }
        if (data.manifest) {
          const details = element("details");
          details.append(element("summary", "Slack app manifest"), element("pre", JSON.stringify(data.manifest, null, 2)));
          panel.append(details);
        }
      }
    }
    panel.hidden = !panel.hidden;
    trigger.setAttribute("aria-expanded", String(!panel.hidden));
  });
  trigger.setAttribute("aria-controls", panel.id);
  trigger.setAttribute("aria-expanded", "false");
  return {trigger, panel};
}

function connectionCard(row) {
  const card = element("article", undefined, "connection");
  const heading = element("div", undefined, "connection-head");
  const name = element("div"), title = element("h3", row.label);
  title.tabIndex = -1;
  name.append(element("span", providerNames[row.provider], "provider"), title);
  heading.append(name, element("span", row.enabled ? "Enabled" : "Disabled", row.enabled ? "badge enabled" : "badge"));
  const meta = element("dl", undefined, "connection-meta");
  for (const [label, value] of [
    ["Setup status", setupStates[row.state] || row.state.replaceAll("_", " ")],
    ["Connected account", row.externalAccount || "Awaiting verification"],
  ]) {
    const pair = element("div");
    pair.append(element("dt", label), element("dd", value));
    meta.append(pair);
  }
  const path = "/admin/api/connections/" + encodeURIComponent(row.id);
  const actions = element("div", undefined, "actions");
  const setup = setupInstructions(row, path);
  actions.append(setup.trigger);
  card.append(heading, meta, actions, setup.panel);
  if (row.provider === "slack") {
    actions.append(button("Install in Slack", async () => {
      const data = await api(path + "/oauth", {method: "POST", revision: row.revision});
      location.assign(data.authorizationUrl);
    }, row.state === "awaiting_installation"));
  }
  actions.append(button("Check credentials", async () => {
    await api(path + "/check", {method: "POST", revision: row.revision});
    await refresh();
    status("Check complete. Send the bot a private message from the account you entered, then refresh status.");
  }, ["unconfigured", "degraded"].includes(row.state)));
  const canEnable = row.state === "ready" && row.inboundVerified && row.externalAccount;
  const toggle = button(row.enabled ? "Disable" : "Enable", async () => {
    await api(path, {method: "PATCH", revision: row.revision, body: {enabled: !row.enabled}});
    await refresh();
    status(row.enabled ? "Connection disabled." : "Connection enabled.");
  }, !row.enabled && canEnable);
  toggle.disabled = !row.enabled && !canEnable;
  actions.append(toggle);
  actions.append(button("Send a test message", async () => {
    const sent = await api(path + "/test", {method: "POST", revision: row.revision, key: crypto.randomUUID()});
    status(`Test message queued (${sent.deliveryId}). Waiting for the messaging app…`);
    for (let i = 0; i < 10; i++) {
      await new Promise(resolve => setTimeout(resolve, 1000));
      const delivery = await api(path + "/deliveries/" + sent.deliveryId);
      if (!["pending", "sending", "retry"].includes(delivery.status)) {
        const code = delivery.errorCode ? " (" + delivery.errorCode + ")" : "";
        status(`Test: ${delivery.status}${code}. If the status says accepted, check the chat to see whether the message arrived.`);
        return;
      }
    }
    status("The test message is still waiting to send. If it takes longer, refresh and check your deployment logs.");
  }, row.enabled && row.state === "ready"));
  if (row.credentialSource === "managed") {
    const details = document.createElement("details"), summary = document.createElement("summary"), form = document.createElement("form");
    details.className = "credentials"; summary.textContent = "Change credentials"; details.append(summary);
    const description = document.createElement("p"); description.textContent = "Fill in only the keys you want to change. Saving turns the connection off. Check the new keys before turning it back on."; form.append(description);
    for (const [name, label, secret] of schemas[row.provider]) if (secret) { const wrap = document.createElement("label"), input = document.createElement("input"); wrap.textContent = label; input.name = name; input.type = "password"; input.autocomplete = "off"; wrap.append(input); form.append(wrap); }
    const save = document.createElement("button"); save.textContent = "Save credentials"; form.append(save);
    onSubmit(form, async data => {
      const credentials = Object.fromEntries([...data].filter(([, value]) => value));
      await api(path, {method: "PATCH", revision: row.revision, body: {credentials}});
      form.reset();
      await refresh();
      status("New credentials saved. Tap Check credentials to continue.");
    });
    details.append(form); card.append(details);
  }
  return card;
}

async function refresh() {
  const session = csrf;
  const items = [];
  let cursor = "";
  do {
    const page = await api("/admin/api/connections?cursor=" + encodeURIComponent(cursor));
    items.push(...page.items);
    cursor = page.nextCursor;
  } while (cursor);
  if (!session || session !== csrf) return;

  const entering = $("#console").hidden;
  $("#login").hidden = true;
  $("#console").hidden = false;
  if (entering) $("#add-panel").open = !items.length;
  const connections = $("#connections");
  const existing = new Map(Array.from(connections.children, node => [node.dataset.id, node]));
  for (const row of items) {
    const previous = existing.get(row.id);
    existing.delete(row.id);
    const signature = JSON.stringify(row);
    if (previous?.dataset.signature === signature) continue;
    const card = connectionCard(row);
    card.dataset.id = row.id;
    card.dataset.signature = signature;
    if (previous) {
      const hadFocus = previous.contains(document.activeElement);
      previous.replaceWith(card);
      if (hadFocus) card.querySelector("h3").focus();
    } else connections.append(card);
  }
  for (const stale of existing.values()) stale.remove();
  if (!items.length) connections.append(element("p", "No connections yet. Add a messaging app below to get started.", "empty"));
  if (entering) $("#connections-title").focus();
}
onSubmit($("#login-form"), async data => {
  const result = await api("/admin/api/session", {method: "POST", body: {token: data.get("token")}});
  $("#login-form").reset();
  csrf = result.csrfToken;
  sessionStorage.setItem("connectionCsrf", csrf);
  await refresh();
  status("");
});

const createForm = $("#create-form");
createForm.elements.provider.onchange = fields;
onSubmit(createForm, async data => {
  const provider = data.get("provider"), config = {}, credentials = {};
  for (const [name,,secret] of schemas[provider]) {
    if (!name.startsWith("template")) (secret ? credentials : config)[name] = data.get(name);
  }
  if (provider === "whatsapp") {
    config.digestTemplates = data.get("templateName")
      ? [{name: data.get("templateName"), language: data.get("templateLanguage")}] : [];
  }
  const created = await api("/admin/api/connections", {
    method: "POST", body: {provider, label: data.get("label"), settings: config, credentials},
  });
  createForm.reset();
  fields();
  await refresh();
  $("#add-panel").open = false;
  document.querySelector(`[data-id="${CSS.escape(created.id)}"] h3`)?.focus();
  status("Connection added. Open Setup instructions to see what to do next.");
});
$("#refresh").onclick = async event => {
  const control = event.currentTarget;
  if (control.ariaDisabled === "true") return;
  control.ariaDisabled = "true";
  try { await refresh(); status("Connection status refreshed."); }
  catch (error) { status(error.message, "error"); }
  finally { control.ariaDisabled = null; }
};
$("#logout").onclick = async () => { try { await api("/admin/api/session", {method:"DELETE"}); } finally { sessionStorage.removeItem("connectionCsrf"); csrf = ""; $("#console").hidden = true; $("#connections").replaceChildren(); $("#create-form").reset(); fields(); $("#login").hidden = false; $("#login-form").elements.token.focus(); status(""); } };
fields(); if (csrf) refresh().catch(() => { sessionStorage.removeItem("connectionCsrf"); csrf = ""; });
