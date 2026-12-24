import summaries from "./replay-samples.generated.json";

export type FixtureId = "acme_onboarding" | "northstar_onboarding";

// Build-time synthetic data only: the same packaged requests used by replay.
export const replaySamples = summaries.map((sample) => ({
  ...sample,
  id: sample.id as FixtureId,
}));
