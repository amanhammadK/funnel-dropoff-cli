const ONBOARDING_STAGES = [
  { id: "signup", name: "Account Creation", order: 1 },
  { id: "email_verify", name: "Email Verification", order: 2 },
  { id: "profile_setup", name: "Profile Setup", order: 3 },
  { id: "onboarding_tour", name: "Onboarding Tour", order: 4 },
  { id: "first_action", name: "First Action", order: 5 },
  { id: "integration", name: "Integration Setup", order: 6 },
  { id: "team_invite", name: "Team Invitation", order: 7 },
  { id: "completed", name: "Fully Activated", order: 8 },
];

const USER_TYPE_PROFILES: Record<string, { stages: string[]; expectedTime: number; priority: string }> = {
  individual: { stages: ["signup", "email_verify", "profile_setup", "onboarding_tour", "first_action"], expectedTime: 3, priority: "engagement" },
  team: { stages: ["signup", "email_verify", "profile_setup", "onboarding_tour", "first_action", "team_invite"], expectedTime: 5, priority: "collaboration" },
  enterprise: { stages: ["signup", "email_verify", "profile_setup", "onboarding_tour", "first_action", "integration", "team_invite"], expectedTime: 10, priority: "integration" },
};

const FRICTION_PATTERNS: Record<string, { pattern: RegExp; severity: number; recommendation: string }> = {
  repeated_failure: { pattern: /fail|error|retry/i, severity: 7, recommendation: "User experiencing repeated failures - provide guided assistance" },
  long_dwell: { pattern: /dwell|idle|timeout|stuck/i, severity: 6, recommendation: "User spending excessive time - offer contextual help" },
  back_navigation: { pattern: /back|return|previous|undo/i, severity: 4, recommendation: "User navigating backwards - simplify current step" },
  abandon: { pattern: /abandon|drop|exit|close|quit/i, severity: 9, recommendation: "User likely to abandon - trigger re-engagement flow" },
  skip: { pattern: /skip|later|not now|remind/i, severity: 3, recommendation: "User skipping step - defer and follow up later" },
};

function detectStageFromEvents(events: any[]): { currentStage: string; completedStages: string[]; stageHistory: { stage: string; timestamp: string; duration: number }[] } {
  const completed = new Set<string>();
  const stageHistory: { stage: string; timestamp: string; duration: number }[] = [];
  let lastTimestamp: Date | null = null;
  let lastStage: string | null = null;

  for (const event of events) {
    const eventType = (event.type || event.action || "").toLowerCase();
    const timestamp = new Date(event.timestamp || event.date || Date.now());

    let detectedStage: string | null = null;

    if (eventType.includes("signup") || eventType.includes("register") || eventType.includes("create_account")) {
      detectedStage = "signup";
    } else if (eventType.includes("email") && (eventType.includes("verify") || eventType.includes("confirm"))) {
      detectedStage = "email_verify";
    } else if (eventType.includes("profile") || eventType.includes("setup")) {
      detectedStage = "profile_setup";
    } else if (eventType.includes("tour") || eventType.includes("walkthrough") || eventType.includes("tutorial")) {
      detectedStage = "onboarding_tour";
    } else if (eventType.includes("first") || eventType.includes("action") || eventType.includes("complete")) {
      detectedStage = "first_action";
    } else if (eventType.includes("integrat") || eventType.includes("connect") || eventType.includes("api")) {
      detectedStage = "integration";
    } else if (eventType.includes("invite") || eventType.includes("team") || eventType.includes("member")) {
      detectedStage = "team_invite";
    }

    if (detectedStage) {
      completed.add(detectedStage);
      const stageConfig = ONBOARDING_STAGES.find(s => s.id === detectedStage);
      const duration = lastTimestamp ? (timestamp.getTime() - lastTimestamp.getTime()) / (1000 * 60 * 60) : 0;
      stageHistory.push({ stage: detectedStage, timestamp: timestamp.toISOString(), duration: Math.round(duration * 10) / 10 });
      lastTimestamp = timestamp;
      lastStage = detectedStage;
    }
  }

  const completedArr = [...completed];
  const maxOrder = completedArr.reduce((max, s) => {
    const stage = ONBOARDING_STAGES.find(st => st.id === s);
    return stage && stage.order > max ? stage.order : max;
  }, 0);

  const currentStage = ONBOARDING_STAGES.find(s => s.order === maxOrder + 1)?.id || "completed";

  return { currentStage, completedStages: completedArr, stageHistory };
}

function detectFrictionPoints(events: any[]): { point: string; severity: number; recommendation: string; affectedStage: string }[] {
  const frictionPoints: { point: string; severity: number; recommendation: string; affectedStage: string }[] = [];

  for (const event of events) {
    const raw = JSON.stringify(event).toLowerCase();
    for (const [key, { pattern, severity, recommendation }] of Object.entries(FRICTION_PATTERNS)) {
      if (pattern.test(raw)) {
        const stage = event.stage || event.context || "unknown";
        frictionPoints.push({ point: key, severity, recommendation, affectedStage: stage });
      }
    }
  }

  const timeBetweenEvents: number[] = [];
  const sortedEvents = [...events].sort((a, b) => new Date(a.timestamp || 0).getTime() - new Date(b.timestamp || 0).getTime());
  for (let i = 1; i < sortedEvents.length; i++) {
    const prev = new Date(sortedEvents[i - 1].timestamp || 0).getTime();
    const curr = new Date(sortedEvents[i].timestamp || 0).getTime();
    const diff = (curr - prev) / (1000 * 60 * 60);
    if (diff > 24) {
      frictionPoints.push({
        point: "long_gap",
        severity: 5,
        recommendation: `${Math.round(diff)}h gap between activities - user may have lost momentum`,
        affectedStage: sortedEvents[i].stage || "unknown",
      });
    }
    timeBetweenEvents.push(diff);
  }

  const uniqueFriction = frictionPoints.filter((fp, i, arr) =>
    arr.findIndex(f => f.point === fp.point && f.affectedStage === fp.affectedStage) === i
  );

  return uniqueFriction.sort((a, b) => b.severity - a.severity);
}

function personalizeFlow(currentStage: string, userType: string, frictionPoints: { point: string; severity: number }[]): { nextStep: string; adaptations: string[]; skipStages: string[] } {
  const profile = USER_TYPE_PROFILES[userType] || USER_TYPE_PROFILES.individual;
  const adaptations: string[] = [];
  const skipStages: string[] = [];

  const highSeverityFrictions = frictionPoints.filter(fp => fp.severity >= 7);
  if (highSeverityFrictions.length > 0) {
    adaptations.push("High friction detected - simplify onboarding experience");
    adaptations.push("Offer live chat or guided setup assistance");
  }

  if (userType === "individual") {
    skipStages.push("integration", "team_invite");
    adaptations.push("Individual user: skip enterprise-focused steps");
  } else if (userType === "enterprise") {
    adaptations.push("Enterprise user: emphasize integration and team features");
  }

  const currentIdx = profile.stages.indexOf(currentStage);
  const nextStep = profile.stages[currentIdx + 1] || "completed";

  if (frictionPoints.some(fp => fp.point === "skip")) {
    adaptations.push("User has skipped steps - send reminder emails for key steps");
  }

  return { nextStep, adaptations, skipStages };
}

function predictCompletion(
  completedStages: string[],
  userType: string,
  frictionPoints: { severity: number }[]
): { completionPct: number; estimatedDaysRemaining: number; confidence: number } {
  const profile = USER_TYPE_PROFILES[userType] || USER_TYPE_PROFILES.individual;
  const totalStages = profile.stages.length;
  const completed = completedStages.filter(s => profile.stages.includes(s)).length;
  const completionPct = Math.round((completed / totalStages) * 100);

  const avgSeverity = frictionPoints.length > 0
    ? frictionPoints.reduce((sum, fp) => sum + fp.severity, 0) / frictionPoints.length
    : 0;

  const delayFactor = 1 + (avgSeverity * 0.1);
  const remainingStages = totalStages - completed;
  const baseDaysPerStage = profile.expectedTime / totalStages;
  const estimatedDaysRemaining = Math.round(remainingStages * baseDaysPerStage * delayFactor * 10) / 10;

  const confidence = Math.max(0.2, Math.min(1, 1 - (frictionPoints.length * 0.1) - (avgSeverity * 0.05)));

  return { completionPct, estimatedDaysRemaining, confidence: Math.round(confidence * 100) / 100 };
}

function generateRecommendations(
  currentStage: string,
  frictionPoints: { point: string; severity: number; recommendation: string }[],
  completionPct: number,
  userType: string
): string[] {
  const recs: string[] = [];

  if (completionPct < 25) {
    recs.push("Early stage: focus on quick wins to build momentum");
  } else if (completionPct < 50) {
    recs.push("Mid-onboarding: highlight value proposition to maintain engagement");
  } else if (completionPct < 75) {
    recs.push("Late stage: guide toward first 'aha' moment");
  } else {
    recs.push("Nearly complete: remove remaining friction to convert");
  }

  const highFriction = frictionPoints.filter(fp => fp.severity >= 7);
  for (const fp of highFriction.slice(0, 3)) {
    recs.push(fp.recommendation);
  }

  if (userType === "enterprise" && completionPct < 50) {
    recs.push("Enterprise user: offer dedicated onboarding specialist");
  }

  if (frictionPoints.some(fp => fp.point === "abandon")) {
    recs.push("Trigger re-engagement email sequence for at-risk users");
  }

  return recs;
}

export async function processItem(input: string, params: any = {}): Promise<any> {
  let events: any[] = [];
  let userType = "individual";

  try {
    const parsed = JSON.parse(input);
    events = parsed.events || parsed.activity || (Array.isArray(parsed) ? parsed : []);
    userType = parsed.userType || parsed.type || "individual";
  } catch {
    events = [{ type: input, timestamp: new Date().toISOString() }];
  }

  if (events.length === 0) {
    return {
      status: "completed", input, error: "No events provided",
      stage: null, completionPct: 0, frictionPoints: [], recommendations: [],
    };
  }

  const { currentStage, completedStages, stageHistory } = detectStageFromEvents(events);
  const frictionPoints = detectFrictionPoints(events);
  const { nextStep, adaptations, skipStages } = personalizeFlow(currentStage, userType, frictionPoints);
  const { completionPct, estimatedDaysRemaining, confidence } = predictCompletion(completedStages, userType, frictionPoints);
  const recommendations = generateRecommendations(currentStage, frictionPoints, completionPct, userType);

  return {
    status: "completed", input,
    stage: currentStage,
    nextStep,
    completionPct,
    estimatedDaysRemaining,
    predictionConfidence: confidence,
    completedStages,
    stageHistory,
    frictionPoints: frictionPoints.map(fp => ({ point: fp.point, severity: fp.severity, stage: fp.affectedStage })),
    adaptations,
    skipStages,
    recommendations,
    timestamp: new Date().toISOString(),
  };
}
