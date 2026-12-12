(() => {
  const get = id => document.getElementById(id);
  function select(id, value) {
    const control = get(id);
    control.value = value;
    control.dispatchEvent(new Event("change"));
  }
  if (document.documentElement.scrollWidth > innerWidth) return "overflow";
  select("family", 0);
  if (get("build").selectedOptions[0].text !== "Balanced" || get("total").textContent !== "128K") return "preset";
  select("context", 0);
  if (get("usable").textContent !== "6,656" || get("output").textContent !== "1,024") return "budget";
  select("context", 6);
  if (!get("warning").textContent || get("total").textContent !== "1M") return "warning";
  select("family", 1);
  select("build", 1);
  if (get("total").textContent !== "64K") return "switch";
  get("start").click();
  if (!get("start").disabled || get("stop").disabled) return "active";
  get("linked").click();
  if (get("start").disabled) return "link";
  get("linked").click();
  get("stop").click();
  if (get("start").disabled || !get("stop").disabled) return "stop";
  for (const reason of ["external", "pending", "error"]) {
    select("scenario", reason);
    if (!get("start").disabled || !get("stop").disabled) return reason;
  }
  select("family", 0);
  const grid = document.querySelector(".grid");
  if (grid.scrollWidth > grid.clientWidth || grid.clientHeight < 60) return "grid size";
  if (get("start").getBoundingClientRect().bottom > innerHeight) return "action bar";
  return document.documentElement.scrollWidth <= innerWidth;
})()
