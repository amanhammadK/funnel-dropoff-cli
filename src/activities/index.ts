import { llm, configured } from "./llm.js";

interface OnboardingStage {
  name: string;
  order: number;
  completed: boolean;
  timestamp: string;
}

interface UserProfile {
  role: "developer" | "manager" | "executive" | "unknown";
  companySize: "solo" | "small" | "medium" | "large" | "enterprise";
  useCase: string;
  techStack: string[];
}

interface FrictionPoint {
  stage: string;
  dropOffRate: number;
  commonErrors: string[];
  userFeedback: string[];
}

interface OnboardingProgress {
  accountId: string;
  email: string;
  plan: string;
  profile: UserProfile;
  stages: OnboardingStage[];
  currentStage: string;
  completionPct: number;
  frictionPoints: FrictionPoint[];
  recommendations: string[];
  estimatedCompletion: string;
}

const STAGE_DEFINITIONS = [
  { name: "account_created", order: 1 },
  { name: "email_verified", order: 2 },
  { name: "profile_completed", order: 3 },
  { name: "workspace_setup", order: 4 },
  { name: "first_integration", order: 5 },
  { name: "team_invited", order: 6 },
  { name: "first_action", order: 7 },
  { name: "onboarding_complete", order: 8 },
];

function inferUserProfile(email: string, plan: string, metadata?: Record<string, unknown>): UserProfile {
  const domain = email.split("@")[1]?.toLowerCase() || "";

  let role: UserProfile["role"] = "unknown";
  if (/\b(developer|eng|dev|swe|architect)\b/i.test(domain) || /\b(dev|engineer|architect)\b/i.test(email)) {
    role = "developer";
  } else if (/\b(manager|pm|lead|director|vp|cto|ceo)\b/i.test(email)) {
    role = "manager";
  } else if (/\b(exec|founder|owner|president)\b/i.test(domain) || plan === "enterprise") {
    role = "executive";
  }

  let companySize: UserProfile["companySize"] = "small";
  const enterpriseDomains = ["google.com", "microsoft.com", "amazon.com", "apple.com", "meta.com"];
  if (enterpriseDomains.some(d => domain.includes(d))) companySize = "enterprise";
  else if (plan === "enterprise") companySize = "enterprise";
  else if (plan === "pro") companySize = "medium";
  else companySize = "small";

  const techStack: string[] = [];
  if (metadata) {
    if (metadata.stack && typeof metadata.stack === "string") {
      techStack.push(...metadata.stack.split(",").map(s => s.trim()));
    }
  }

  return { role, companySize, useCase: metadata?.useCase as string || "", techStack };
}

function detectCompletedStages(actions: string[]): OnboardingStage[] {
  const completed: OnboardingStage[] = [];
  const now = new Date().toISOString();

  const stageDetectionPatterns: Record<string, RegExp[]> = {
    account_created: [/\bcreated?\b/i, /\bregister/i, /\baccount\b/i, /\bsign.?up/i],
    email_verified: [/\bverified?\b/i, /\bconfirm/i, /\bemail.*verified/i],
    profile_completed: [/\bprofile/i, /\bcompleted?\b/i, /\bsetup.*profile/i],
    workspace_setup: [/\bworkspace/i, /\bsetup/i, /\bconfigure/i, /\bsettings?\b/i],
    first_integration: [/\bintegrat/i, /\bapi.*key/i, /\bconnect/i, /\bwebhook/i],
    team_invited: [/\binvite/i, /\bteam/i, /\bmember/i, /\badd.*user/i],
    first_action: [/\bfirst.*action/i, /\bcreated?\b/i, /\bused\b/i, /\btrigger/i],
    onboarding_complete: [/\bcomplete/i, /\bfinish/i, /\bdone/i],
  };

  for (const [stageName, patterns] of Object.entries(stageDetectionPatterns)) {
    const stageDef = STAGE_DEFINITIONS.find(s => s.name === stageName)!;
    const isCompleted = actions.some(action =>
      patterns.some(p => p.test(action))
    );

    if (isCompleted) {
      completed.push({
        name: stageName,
        order: stageDef.order,
        completed: true,
        timestamp: now,
      });
    }
  }

  return completed.sort((a, b) => a.order - b.order);
}

function calculateFriction(stages: OnboardingStage[]): FrictionPoint[] {
  const frictionPoints: FrictionPoint[] = [];
  const completedNames = new Set(stages.filter(s => s.completed).map(s => s.name));

  for (let i = 0; i < STAGE_DEFINITIONS.length; i++) {
    const current = STAGE_DEFINITIONS[i];
    const previous = STAGE_DEFINITIONS[i - 1];

    if (previous && completedNames.has(previous.name) && !completedNames.has(current.name)) {
      frictionPoints.push({
        stage: current.name,
        dropOffRate: 0.7,
        commonErrors: [`${previous.name} completed but ${current.name} not started`],
        userFeedback: [],
      });
    }
  }

  if (stages.filter(s => s.completed).length < 3) {
    frictionPoints.push({
      stage: "early",
      dropOffRate: 0.5,
      commonErrors: ["Low initial engagement", "Possible confusion about next steps"],
      userFeedback: [],
    });
  }

  return frictionPoints;
}

function generateRecommendations(
  profile: UserProfile,
  stages: OnboardingStage[],
  frictionPoints: FrictionPoint[]
): string[] {
  const recommendations: string[] = [];
  const completedNames = new Set(stages.filter(s => s.completed).map(s => s.name));

  if (!completedNames.has("email_verified")) {
    recommendations.push("Send email verification reminder with direct link");
  }

  if (!completedNames.has("workspace_setup")) {
    if (profile.role === "developer") {
      recommendations.push("Show developer quickstart guide with API setup instructions");
    } else if (profile.role === "manager") {
      recommendations.push("Show team dashboard setup wizard with bulk import options");
    } else {
      recommendations.push("Guide through workspace configuration step-by-step");
    }
  }

  if (!completedNames.has("first_integration")) {
    if (profile.techStack.length > 0) {
      recommendations.push(`Suggest ${profile.techStack[0]} integration based on detected tech stack`);
    } else {
      recommendations.push("Recommend most popular integration for their use case");
    }
  }

  if (!completedNames.has("team_invited") && profile.companySize !== "solo") {
    recommendations.push("Prompt to invite team members for collaborative onboarding");
  }

  if (frictionPoints.length > 0) {
    recommendations.push(`Address friction at stage: ${frictionPoints[0].stage}`);
  }

  if (stages.length > 0 && stages.filter(s => s.completed).length < 3) {
    recommendations.push("Send onboarding progress email showing what's been accomplished");
  }

  if (completedNames.size >= 6) {
    recommendations.push("User is progressing well â€” suggest advanced features");
  }

  return recommendations.slice(0, 5);
}

function predictCompletion(
  stages: OnboardingStage[],
  profile: UserProfile,
  frictionPoints: FrictionPoint[]
): { estimatedCompletion: string; completionPct: number } {
  const completed = stages.filter(s => s.completed).length;
  const total = STAGE_DEFINITIONS.length;
  const completionPct = Math.round((completed / total) * 100);

  const baseDaysPerStage: Record<string, number> = {
    account_created: 0,
    email_verified: 0.5,
    profile_completed: 1,
    workspace_setup: 2,
    first_integration: 3,
    team_invited: 5,
    first_action: 7,
    onboarding_complete: 10,
  };

  let estimatedDays = 0;
  for (const stage of STAGE_DEFINITIONS) {
    if (!stages.some(s => s.name === stage.name && s.completed)) {
      estimatedDays += baseDaysPerStage[stage.name] || 2;
    }
  }

  const roleMultiplier: Record<string, number> = {
    developer: 0.7,
    manager: 1.0,
    executive: 1.3,
    unknown: 1.0,
  };
  estimatedDays *= roleMultiplier[profile.role] || 1.0;

  if (frictionPoints.length > 2) estimatedDays *= 1.5;

  const estimatedDate = new Date();
  estimatedDate.setDate(estimatedDate.getDate() + Math.max(1, Math.round(estimatedDays)));

  return {
    estimatedCompletion: estimatedDate.toISOString().split("T")[0],
    completionPct,
  };
}

export async function createAccount(email: string, plan = "free"): Promise<{ accountId: string; email: string; plan: string }> {
  const accountId = "acct_" + Math.random().toString(36).slice(2, 10);
  return { accountId, email, plan };
}

export async function sendWelcome(email: string, plan: string): Promise<string> {
  if (!configured()) return `Welcome email queued for ${email} (${plan})`;
  return llm(`Write a friendly welcome email for a new ${plan} customer at ${email}.`, "You are a CRM copywriter.");
}

export async function provision(plan: string): Promise<{ resources: string[] }> {
  const base = ["workspace", "api_key"];
  if (plan === "pro") base.push("priority_support");
  if (plan === "enterprise") base.push("priority_support", "sso", "dedicated_account_manager");
  return { resources: base };
}

export async function trackProgress(accountId: string, actions: string[], metadata?: Record<string, unknown>): Promise<OnboardingProgress> {
  const stages = detectCompletedStages(actions);
  const profile = inferUserProfile(metadata?.email as string || "", metadata?.plan as string || "free", metadata);
  const frictionPoints = calculateFriction(stages);
  const recommendations = generateRecommendations(profile, stages, frictionPoints);
  const { estimatedCompletion, completionPct } = predictCompletion(stages, profile, frictionPoints);

  const currentStage = stages.length > 0
    ? stages[stages.length - 1].name
    : "not_started";

  return {
    accountId,
    email: (metadata?.email as string) || "",
    plan: (metadata?.plan as string) || "free",
    profile,
    stages,
    currentStage,
    completionPct,
    frictionPoints,
    recommendations,
    estimatedCompletion,
  };
}

export async function notify(account: any): Promise<boolean> {
  return true;
}
