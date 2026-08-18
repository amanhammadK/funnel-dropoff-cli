import { createAccount, sendWelcome, provision, notify } from "./activities/index.js";

export async function run(args: any): Promise<any> {
  const plan = args.plan || "free";
  const account = await createAccount(args.email, plan);
  const welcome = await sendWelcome(args.email, plan);
  const resources = await provision(plan);
  await notify(account);
  return { configured: configured(), account, welcome, resources };
}
