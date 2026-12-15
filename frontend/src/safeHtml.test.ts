// @vitest-environment jsdom
import { describe, expect, it } from "vitest";
import { cleanHtml, subjectOf } from "./safeHtml";

describe("cleanHtml", () => {
  it.each(["<img src=x onerror=alert(1)>", "<script>alert(1)</script>", "<svg onload=alert(1)></svg>",
    "<a href='javascript:alert(1)'>x</a>", "<p onclick=alert(1)>x</p>", "<iframe srcdoc='<script>alert(1)</script>'></iframe>"])(
    "removes the attack: %s", (attack) => {
      expect(cleanHtml(`<h2>Title ${attack}</h2>`)).not.toMatch(/<img|<script|<svg|<a|<iframe|onerror|onload|onclick|javascript:/i);
    });

  it("keeps the report's own look", () => {
    const html = cleanHtml('<h2 style="color:#dc2626">PHISHING</h2><ul><li><b>x</b></li></ul>');
    expect(html).toContain("color:");
    expect(html).toContain("<ul><li><b>x</b></li></ul>");
  });

  it("keeps only the colour of a style", () => {
    const html = cleanHtml('<p style="color:red;position:fixed;background:url(https://evil.example/x)">x</p>');
    expect(html).not.toMatch(/position|url|evil/);
    expect(html).toContain("red");
  });

  it("keeps escaped text as text", () => {
    expect(cleanHtml("<p>&lt;img src=x onerror=alert(1)&gt;</p>")).toBe("<p>&lt;img src=x onerror=alert(1)&gt;</p>");
  });
});

describe("subjectOf", () => {
  it("shows an escaped subject as normal text", () => {
    expect(subjectOf("<p>To: a@b.com<br>Subject: R&amp;D &lt;script&gt;</p><p>hi</p>", "file")).toBe("R&D <script>");
  });
  it("falls back to the file name", () => expect(subjectOf("<p>hi</p>", "file")).toBe("file"));
});
