import { Server } from "@modelcontextprotocol/sdk/server/index.js";
import { run } from "./workflow.js";

export const server = new Server(
  { name: "customer-onboarding-flow", version: "1.0.0" },
  { capabilities: { tools: {} } }
);

server.setRequestHandler("list_tools", async () => ({
  tools: [
    {
      name: "onboard_customer",
      description: "Onboard a new customer: create account, send welcome, provision, notify",
      inputSchema: { type: "object", properties: {          email: { type: "string", description: "Customer email" },
          plan: { type: "string", description: "Plan: free, pro, enterprise" },
      }, required: ["email"] },
    },
  ],
}));

server.setRequestHandler("call_tool", async (request) => {
  const { name, arguments: args } = request.params;
  if (name === "onboard_customer") {
    const result = await run(args);
    return { content: [{ type: "text", text: JSON.stringify(result, null, 2) }] };
  }
  throw new Error("Unknown tool");
});
