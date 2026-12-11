// Client-side filters for the rooftop list. No dependencies.
(function () {
  var rows = Array.prototype.slice.call(document.querySelectorAll("[data-rows] > li"));
  var chips = Array.prototype.slice.call(document.querySelectorAll("[data-filter]"));
  var hood = document.querySelector("[data-hood-select]");
  var count = document.querySelector("[data-count]");
  if (!rows.length) return;

  var tests = {
    winter: function (r) { return r.dataset.winter === "enclosed/heated" || r.dataset.winter === "partially covered"; },
    reserve: function (r) { return ["accepted", "required", "groups only"].indexOf(r.dataset.reservations) !== -1; },
    allages: function (r) { return r.dataset.age.indexOf("all ages") === 0; },
    sunset: function (r) { return /sunset/i.test(r.dataset.views) || /sunset/i.test(r.dataset.good); },
    groups: function (r) { return /groups|bachelorette/.test(r.dataset.good); },
    music: function (r) { return /live music/.test(r.dataset.good); },
    pool: function (r) { return /pool day/.test(r.dataset.good); }
  };

  function apply() {
    var active = chips.filter(function (c) { return c.getAttribute("aria-pressed") === "true"; })
                      .map(function (c) { return c.dataset.filter; });
    var h = hood ? hood.value : "";
    var shown = 0;
    rows.forEach(function (r) {
      var ok = active.every(function (k) { return tests[k](r); }) && (!h || r.dataset.hood === h);
      r.hidden = !ok;
      if (ok) shown++;
    });
    if (count) {
      count.textContent = shown === rows.length ? "Showing all " + rows.length + "." :
        shown === 0 ? "No rooftop matches every filter. Turn one off to see more." :
        "Showing " + shown + " of " + rows.length + ".";
    }
  }

  chips.forEach(function (c) {
    c.addEventListener("click", function () {
      c.setAttribute("aria-pressed", c.getAttribute("aria-pressed") === "true" ? "false" : "true");
      apply();
    });
  });
  if (hood) hood.addEventListener("change", apply);

  // Deep links like /rooftops/?winter=1 preselect a filter.
  var params = new URLSearchParams(location.search);
  chips.forEach(function (c) { if (params.get(c.dataset.filter) === "1") c.setAttribute("aria-pressed", "true"); });
  apply();
})();
