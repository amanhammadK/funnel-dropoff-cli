import { proxyActivities } from '@temporalio/workflow';
import type * as activities from './activities/index.js';

const { createAccount, sendWelcome, provision, trackProgress, notify } = proxyActivities<typeof activities>({ startToCloseTimeout: '1 minute' });

export async function CustomerOnboardingFlowMagicPipeline(): Promise<string> {
  console.log('Initiating distributed onboarding workflow...');

  const account = await createAccount('new@example.com', 'pro');
  await sendWelcome(account.email, account.plan);
  await provision(account.plan);

  const progress = await trackProgress(
    account.accountId,
    ['account_created', 'email_sent', 'workspace_setup'],
    { email: account.email, plan: account.plan }
  );

  await notify(progress);

  const summary = `Workflow completed. Account: ${account.accountId}, Plan: ${account.plan}, Stage: ${progress.currentStage}, Completion: ${progress.completionPct}%.`;
  console.log(summary);
  return summary;
}
