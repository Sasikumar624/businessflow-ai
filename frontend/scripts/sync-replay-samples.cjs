// The backend fixtures are authoritative; bundle only public synthetic summary fields.
const fs = require("node:fs");
const path = require("node:path");
const ids = ["acme_onboarding", "northstar_onboarding"];
const summaries = ids.map((id) => {
  const fixture = JSON.parse(
    fs.readFileSync(
      path.join(__dirname, "../../backend/app/fixtures", `${id}.json`),
      "utf8",
    ),
  );
  if (fixture.fixture_id !== id || fixture.mode !== "replay")
    throw new Error("Invalid replay sample contract");
  return {
    id,
    company: fixture.request.company_name,
    contact: fixture.request.contact_name,
    email: fixture.request.contact_email,
  };
});
fs.writeFileSync(
  path.join(__dirname, "../lib/replay-samples.generated.json"),
  JSON.stringify(summaries, null, 2) + "\n",
);
