/** Shared i18n/theme constants (no "use client": the server root layout imports them). */
export const LOCALE_STORAGE_KEY = "intervo:locale";
export const THEME_STORAGE_KEY = "intervo:theme";

/** Inline script for the root layout: apply the stored locale and theme before first paint. */
export const PREPAINT_SCRIPT = `(function(){try{var l=localStorage.getItem("${LOCALE_STORAGE_KEY}");if(l==="ar"||l==="en"){document.documentElement.lang=l;document.documentElement.dir=l==="ar"?"rtl":"ltr";}var t=localStorage.getItem("${THEME_STORAGE_KEY}");var d=t?t==="dark":window.matchMedia("(prefers-color-scheme: dark)").matches;if(d)document.documentElement.classList.add("dark");}catch(e){}})();`;
