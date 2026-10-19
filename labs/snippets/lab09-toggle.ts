function toggle(view: View) {
  if (view.mode === "list") { view.mode = "grid"; }
  else if (view.mode === "grid") { view.mode = "list"; }
  else { view.mode = "list"; }
}
