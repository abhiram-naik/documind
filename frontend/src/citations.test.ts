import { describe, expect, it } from "vitest";
import { bytes, findSpan, ms, pct, splitCitations } from "./citations";

describe("splitCitations", () => {
  it("separates text and citation markers", () => {
    expect(splitCitations("Uptime is 99.95% [1][3]. Done [2]")).toEqual([
      { kind: "text", text: "Uptime is 99.95% " },
      { kind: "cite", n: 1 },
      { kind: "cite", n: 3 },
      { kind: "text", text: ". Done " },
      { kind: "cite", n: 2 },
    ]);
  });
  it("leaves answers without citations alone", () => {
    expect(splitCitations("No answer.")).toEqual([{ kind: "text", text: "No answer." }]);
  });
  it("ignores non-numeric brackets", () => {
    expect(splitCitations("[a] text")).toEqual([{ kind: "text", text: "[a] text" }]);
  });
});

describe("findSpan", () => {
  it("finds the chunk inside the page", () => {
    expect(findSpan("aaa bbb ccc", "bbb", 4)).toEqual([4, 7]);
    expect(findSpan("aaa", "zzz")).toBeNull();
  });
});

describe("formatters", () => {
  it("formats numbers", () => {
    expect(pct(0.9286)).toBe("93%");
    expect(pct(null)).toBe("n/a");
    expect(ms(0.25)).toBe("0.25 ms");
    expect(ms(1500)).toBe("1.5 s");
    expect(bytes(2048)).toBe("2 KB");
  });
});
