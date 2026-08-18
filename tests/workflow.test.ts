import { describe, it, expect } from "vitest";
import { run } from "../src/workflow.js";

describe("Customer Onboarding Flow", () => {
  it("should execute workflow", async () => {
    const r = await run({test: true});
    expect(r).toBeDefined();
    expect(r).toHaveProperty("configured");
    expect(r).toHaveProperty("account");
    expect(r).toHaveProperty("welcome");
    expect(r).toHaveProperty("resources");
  });
});
