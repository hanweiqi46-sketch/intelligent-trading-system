// 浅色/深色主题。当前选择保存在 <html> 元素的 data-theme 属性里；CSS 通过
// :root[data-theme="..."] 这些选择器块来响应它的变化。选择结果会持久化保存在 localStorage 中。

const KEY = "trading-floor-theme";
type Theme = "dark" | "light";

function apply(theme: Theme): void {
  document.documentElement.dataset.theme = theme;
  window.dispatchEvent(new Event("themechange"));
}

export function initTheme(button: HTMLButtonElement): void {
  const saved = (localStorage.getItem(KEY) as Theme | null) ?? "dark";
  apply(saved);
  button.addEventListener("click", () => {
    const next: Theme = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    apply(next);
    localStorage.setItem(KEY, next);
  });
}
