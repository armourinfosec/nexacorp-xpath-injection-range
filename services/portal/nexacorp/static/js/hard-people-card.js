/* NexaCorp Portal: saves the signed-in employee's directory card (People > My directory card) through the
   Workplace GraphQL API. */
(function () {
  "use strict";
  var ENDPOINT = "/graphql";
  var MUTATION = "mutation SaveDirectoryCard($input: DirectoryCardInput!) {\n" +
    "  updateDirectoryCard(input: $input) { pronouns desk statusMessage updated }\n}";
  var form = document.querySelector("form[data-card-form]");
  if (!form) { return; }
  var status = form.querySelector("[data-card-status]");

  function show(text) {
    if (status) { status.textContent = text; }
  }

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var token = form.querySelector("input[name=csrf_token]").value;
    var input = {
      pronouns: form.elements.pronouns.value.trim(),
      desk: form.elements.desk.value.trim(),
      statusMessage: form.elements.statusMessage.value.trim()
    };
    show("Saving…");
    fetch(ENDPOINT, {
      method: "POST",
      credentials: "same-origin",
      headers: { "Content-Type": "application/json", "Accept": "application/json", "X-CSRF-Token": token },
      body: JSON.stringify({ query: MUTATION, variables: { input: input }, operationName: "SaveDirectoryCard" })
    }).then(function (response) {
      return response.json();
    }).then(function (result) {
      if (result && result.data && result.data.updateDirectoryCard) {
        window.location.reload();
        return;
      }
      var error = result && result.errors && result.errors[0];
      show((error && error.message) || "Your card could not be saved.");
    }).catch(function () {
      show("Your card could not be saved. Try again.");
    });
  });
}());
