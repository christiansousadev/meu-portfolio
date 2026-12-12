(() => {
  let theme = "dark";
  try {
    theme = localStorage.getItem("portfolio_theme") === "light" ? "light" : "dark";
  } catch { /* The default also works with storage disabled. */ }
  document.documentElement.dataset.theme = theme;
})();
