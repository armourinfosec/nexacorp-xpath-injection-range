/* NexaCorp Portal: live username check on the new starter form. */
(function () {
  "use strict";
  var input = document.getElementById("username");
  var status = document.getElementById("username-status");
  if (!input || !status) { return; }
  var url = input.getAttribute("data-check-url");
  var timer = null;
  var sequence = 0;

  function show(text, state) {
    status.textContent = text;
    status.className = "username-status" + (state ? " is-" + state : "");
  }

  function check() {
    var value = input.value.trim();
    var mine = ++sequence;
    if (!value) { show("", ""); return; }
    show("Checking…", "pending");
    fetch(url + "?username=" + encodeURIComponent(value), {
      credentials: "same-origin",
      headers: { "Accept": "application/json" }
    }).then(function (response) {
      if (!response.ok) { throw new Error("check failed"); }
      return response.json();
    }).then(function (body) {
      if (mine !== sequence) { return; }
      if (body.available === true) { show("Available", "ok"); } else { show("Already taken", "taken"); }
    }).catch(function () {
      if (mine === sequence) { show("We couldn't check this username just now.", ""); }
    });
  }

  input.addEventListener("input", function () {
    window.clearTimeout(timer);
    timer = window.setTimeout(check, 350);
  });
  if (input.value.trim()) { check(); }
}());
