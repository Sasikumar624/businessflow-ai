// Offline component-handler checks; these do not replace rendered browser acceptance.
const assert = require("node:assert/strict");
const fs = require("node:fs");
const ts = require("typescript");
const React = require("react");

for (const extension of [".ts", ".tsx"]) {
  require.extensions[extension] = (module, filename) => {
    const result = ts.transpileModule(fs.readFileSync(filename, "utf8"), {
      compilerOptions: {
        module: ts.ModuleKind.CommonJS,
        jsx: ts.JsxEmit.ReactJSX,
        esModuleInterop: true,
      },
      fileName: filename,
    });
    module._compile(result.outputText, filename);
  };
}

let slots = [],
  cursor = 0;
React.useState = (initial) => {
  const index = cursor++;
  if (!(index in slots))
    slots[index] = typeof initial === "function" ? initial() : initial;
  return [
    slots[index],
    (next) => {
      slots[index] = typeof next === "function" ? next(slots[index]) : next;
    },
  ];
};
React.useEffect = () => {};
function render(Component, props) {
  cursor = 0;
  return Component(props);
}
function nodes(element) {
  if (!element || typeof element !== "object") return [];
  const children = [element.props?.children].flat(Infinity);
  return [element, ...children.flatMap(nodes)];
}
function find(tree, predicate) {
  const node = nodes(tree).find(predicate);
  assert.ok(node, "Expected component control");
  return node;
}
function text(node) {
  if (node == null || typeof node === "boolean") return "";
  if (typeof node !== "object") return String(node);
  return [node.props?.children].flat(Infinity).map(text).join("");
}
function button(tree, label) {
  return find(tree, (n) => n.type === "button" && text(n) === label);
}

const workspace = require("../lib/workspace.ts");
const { replaySamples } = require("../lib/replay-samples.ts");
const { PlanReview } = require("../components/plan-review.tsx");
const { TemplatesPanel } = require("../components/workspace-panels.tsx");
const {
  ProfileEditor,
  TaskEditor,
} = require("../components/workspace-forms.tsx");
const { CustomerIntake } = require("../components/customer-intake.tsx");

async function main() {
  for (const sample of replaySamples) {
    const fixture = require(`../../backend/app/fixtures/${sample.id}.json`);
    assert.equal(sample.company, fixture.request.company_name);
    assert.equal(sample.contact, fixture.request.contact_name);
    assert.equal(sample.email, fixture.request.contact_email);
    for (const step of fixture.plan.steps)
      assert.equal(step.arguments.contact_email, sample.email);
  }
  slots = [];
  const fixture = require("../../backend/app/fixtures/acme_onboarding.json");
  const review = render(PlanReview, {
    plan: {
      normalized_request: fixture.request,
      plan: fixture.plan,
      mode: "replay",
      plan_version: 1,
      plan_hash: "a".repeat(64),
    },
    session: { can_create_runs: true, mode: "replay", role: "operator" },
    correctionFixtureId: "northstar_onboarding",
    correctionConsent: false,
  });
  const northstar = find(
    review,
    (n) => n.type === "option" && n.props.value === "northstar_onboarding",
  );
  assert.match(text(northstar), /Dev Patel/);
  assert.equal(button(review, "Replace and replan").props.disabled, true);
  const intake = {
    company_name: "Synthetic Example",
    contact_name: "Demo Contact",
    contact_email: "demo@example.test",
    request_text: "",
    consent_confirmed: true,
    synthetic_confirmed: true,
  };
  let changed;
  const intakeProps = {
    value: intake,
    busy: false,
    correcting: false,
    onChange: (value) => {
      changed = value;
    },
    onSubmit() {},
  };
  const initialForm = render(CustomerIntake, intakeProps);
  const correctionForm = render(CustomerIntake, {
    ...intakeProps,
    correcting: true,
    idPrefix: "correction-",
    actions: ["create_customer"],
  });
  const initialIds = nodes(initialForm)
    .map((node) => node.props?.id)
    .filter(Boolean);
  assert.ok(
    nodes(correctionForm).every(
      (node) => !node.props?.id || !initialIds.includes(node.props.id),
    ),
  );
  assert.ok(!text(correctionForm).includes("upsert crm"));
  find(
    correctionForm,
    (node) => node.props?.id === "correction-company-name",
  ).props.onChange({ target: { value: "Changed synthetic company" } });
  assert.equal(changed.consent_confirmed, false);
  assert.equal(changed.synthetic_confirmed, false);

  const task = {
    title: "Review files",
    description: "Synthetic contract",
    due_date: "2027-01-01",
    status: "DONE",
    completion_note: "Reviewed by staff",
  };
  const template = {
    id: "template-1",
    builtin: false,
    version: 3,
    definition: {
      name: "Rich template",
      description: "Keep description",
      instructions: "Use synthetic data",
      actions: ["create_customer"],
      tasks: [task],
      expected_version: 2,
    },
  };
  const props = {
    session: { role: "operator", csrf_token: "test" },
    templates: [template],
    onError: (message) => {
      if (message) throw new Error(message);
    },
    onSaved: () => {},
  };
  let submitted;
  workspace.workspacePost = async (_path, body) => {
    submitted = body;
    return { ...template, version: 4, definition: body };
  };
  slots = [];
  let tree = render(TemplatesPanel, props);
  button(tree, "Create next version").props.onClick();
  tree = render(TemplatesPanel, props);
  find(tree, (n) => n.props?.id === "template-name").props.onChange({
    target: { value: "Renamed template" },
  });
  tree = render(TemplatesPanel, props);
  await find(tree, (n) => n.type === "form").props.onSubmit({
    preventDefault() {},
  });
  assert.equal(submitted.expected_version, 3);
  assert.deepEqual(submitted.tasks, [task]);
  tree = render(TemplatesPanel, props);
  for (const id of [
    "template-name",
    "template-description",
    "template-instructions",
  ])
    assert.equal(find(tree, (n) => n.props?.id === id).props.value, "");
  assert.equal(button(tree, "Add checklist task").props.disabled, false);
  button(tree, "Create next version").props.onClick();
  tree = render(TemplatesPanel, props);
  button(tree, "Cancel editing").props.onClick();
  tree = render(TemplatesPanel, props);
  assert.equal(
    find(tree, (n) => n.props?.id === "template-description").props.value,
    "",
  );

  slots = [];
  const customer = {
    id: "customer-1",
    revision: 1,
    profile: { ...workspace.emptyProfile },
  };
  const editorProps = { customer, session: {}, onCreated() {}, onError() {} };
  tree = render(ProfileEditor, editorProps);
  find(tree, (n) => n.props?.prefix === "profile-update").props.onChange({
    ...customer.profile,
    notes: "Unsent note",
  });
  tree = render(ProfileEditor, {
    ...editorProps,
    customer: { ...customer, revision: 2 },
  });
  assert.equal(
    find(tree, (n) => n.props?.prefix === "profile-update").props.value.notes,
    "Unsent note",
  );
  assert.equal(
    button(tree, "Submit profile change for approval").props.disabled,
    true,
  );
  button(tree, "Discard profile edit").props.onClick();
  tree = render(ProfileEditor, {
    ...editorProps,
    customer: { ...customer, revision: 2 },
  });
  assert.equal(
    button(tree, "Submit profile change for approval").props.disabled,
    false,
  );

  slots = [];
  const taskProps = {
    customerId: customer.id,
    task: { ...task, id: "task-1", revision: 1 },
    session: {},
    onCreated() {},
    onError() {},
  };
  tree = render(TaskEditor, taskProps);
  tree = render(TaskEditor, {
    ...taskProps,
    task: { ...taskProps.task, revision: 2 },
  });
  assert.equal(
    button(tree, "Submit task change for approval").props.disabled,
    true,
  );
  button(tree, "Discard task edit").props.onClick();
  tree = render(TaskEditor, {
    ...taskProps,
    task: { ...taskProps.task, revision: 2 },
  });
  assert.equal(
    button(tree, "Submit task change for approval").props.disabled,
    false,
  );
  assert.deepEqual(
    workspace.parseCreatedRun({
      run_id: "request",
      status: "NEEDS_INPUT",
      failure_code: null,
      missing_fields: ["contact_email"],
    }).missing_fields,
    ["contact_email"],
  );
  assert.throws(() =>
    workspace.parseCreatedRun({
      run_id: "request",
      status: "FAILED",
      failure_code: null,
      missing_fields: "invalid",
    }),
  );
  console.log(
    "Passed 7 offline contracts: replay facts/confirmation, correction identity/actions/consent, template metadata/reset, profile stale edit, task stale edit, planning details/parser. Browser acceptance remains separate.",
  );
}
main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
