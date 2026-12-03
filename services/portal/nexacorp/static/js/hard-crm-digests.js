/* NexaCorp Portal: saves e-mail digests (Analytics > Email digests). */
(function () {
  "use strict";
  var SAVE_URL = "/api/v1/digests";
  var forms = document.querySelectorAll("form[data-digest-form]");

  Array.prototype.forEach.call(forms, function (form) {
    var status = form.querySelector("[data-digest-status]");

    function show(text) {
      if (status) { status.textContent = text; }
    }

    form.addEventListener("submit", function (event) {
      event.preventDefault();
      var id = form.getAttribute("data-digest-id") || "";
      var token = form.querySelector("input[name=csrf_token]").value;
      var body = {
        name: form.elements.name.value.trim(),
        segment: form.elements.segment.value,
        schedule: form.elements.schedule.value.trim()
      };
      show("Saving…");
      fetch(SAVE_URL + (id ? "/" + encodeURIComponent(id) : ""), {
        method: "POST",
        credentials: "same-origin",
        headers: { "Content-Type": "application/json", "Accept": "application/json", "X-CSRF-Token": token },
        body: JSON.stringify(body)
      }).then(function (response) {
        return response.json().then(function (data) { return { ok: response.ok, data: data }; });
      }).then(function (result) {
        if (result.ok && result.data.digestId) {
          window.location.assign("/analytics/digests/" + encodeURIComponent(result.data.digestId));
          return;
        }
        var error = result.data && result.data.error;
        show((error && error.message) || "The digest could not be saved.");
      }).catch(function () {
        show("The digest could not be saved. Try again.");
      });
    });
  });
}());
