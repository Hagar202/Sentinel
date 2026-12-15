// Reports and outbox emails are HTML. This is the ONLY place that turns HTML text into something a page may show:
// DOMPurify keeps simple text tags and removes scripts, images, links and event handlers.
import DOMPurify from "dompurify";

const purifier = DOMPurify();

// Of every inline style, keep only the text colour (a style could also cover the page or load a tracking image).
purifier.addHook("afterSanitizeAttributes", (node) => {
  const style = (node as HTMLElement).style;
  if (!style || !node.hasAttribute("style")) return;
  const color = style.color;
  node.removeAttribute("style");
  if (color) style.color = color;
});

export const cleanHtml = (html: string) =>
  purifier.sanitize(html, { ALLOWED_TAGS: ["h2", "h3", "p", "b", "i", "ul", "li", "br"], ALLOWED_ATTR: ["style"], ALLOW_DATA_ATTR: false, ALLOW_ARIA_ATTR: false });

/** The subject of a saved email, as plain text. */
export function subjectOf(html: string, fallback: string) {
  const header = new DOMParser().parseFromString(cleanHtml(html), "text/html").querySelector("p")?.textContent ?? "";
  return header.match(/Subject: (.*)/)?.[1]?.trim() || fallback;
}
