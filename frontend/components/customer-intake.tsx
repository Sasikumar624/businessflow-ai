import type { FormEvent } from "react";
import type { CustomerIntake as Intake } from "../lib/types";

export function CustomerIntake({
  value,
  busy,
  correcting,
  onChange,
  onSubmit,
  idPrefix = "",
  actions = ["create_customer", "upsert_crm", "draft_welcome_email"],
}: {
  value: Intake;
  busy: boolean;
  correcting: boolean;
  onChange: (next: Intake) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
  idPrefix?: string;
  actions?: string[];
}) {
  function change(
    field: "company_name" | "contact_name" | "contact_email" | "request_text",
    text: string,
  ) {
    onChange({
      ...value,
      [field]: text,
      consent_confirmed: false,
      synthetic_confirmed: false,
    });
  }
  return (
    <form
      className="stack-form request-form"
      autoComplete="off"
      aria-busy={busy}
      onSubmit={onSubmit}
    >
      <p>
        Private live planning uses your entries. Use fictional details and an
        email ending in .test. Nothing is written to business tables until a
        separate approver approves the exact plan.
      </p>
      <label htmlFor={`${idPrefix}company-name`}>Company name</label>
      <input
        id={`${idPrefix}company-name`}
        name="company_name"
        placeholder="Demo Brickworks"
        required
        minLength={2}
        maxLength={120}
        value={value.company_name}
        onChange={(event) => change("company_name", event.target.value)}
      />
      <label htmlFor={`${idPrefix}contact-name`}>Contact name</label>
      <input
        id={`${idPrefix}contact-name`}
        name="contact_name"
        placeholder="Demo Operator"
        required
        minLength={2}
        maxLength={100}
        value={value.contact_name}
        onChange={(event) => change("contact_name", event.target.value)}
      />
      <label htmlFor={`${idPrefix}contact-email`}>
        Synthetic contact email (.test)
      </label>
      <input
        id={`${idPrefix}contact-email`}
        name="contact_email"
        type="email"
        autoCapitalize="none"
        spellCheck={false}
        placeholder="operator@demo-brickworks.test"
        aria-describedby={`${idPrefix}contact-email-help`}
        title="Use a fictional email ending in .test, such as operator@example.test."
        required
        pattern=".+@.+\.test"
        maxLength={254}
        value={value.contact_email}
        onInvalid={(event) => {
          if (event.currentTarget.validity.patternMismatch) {
            event.currentTarget.setCustomValidity(
              "Use a fictional email ending in .test, such as operator@example.test.",
            );
          }
        }}
        onChange={(event) => {
          event.currentTarget.setCustomValidity("");
          change("contact_email", event.target.value);
        }}
      />
      <p id={`${idPrefix}contact-email-help`} className="field-help">
        Use a fictional .test address. Personal and business email addresses are
        not accepted. Email delivery is disabled.
      </p>
      <label htmlFor={`${idPrefix}request-text`}>
        Onboarding request (optional)
      </label>
      <textarea
        id={`${idPrefix}request-text`}
        name="request_text"
        placeholder="Create the customer and sandbox CRM records, and prepare a welcome email draft."
        rows={3}
        maxLength={4000}
        value={value.request_text}
        onChange={(event) => change("request_text", event.target.value)}
      />
      <label className="consent-row">
        <input
          type="checkbox"
          required
          checked={value.synthetic_confirmed}
          onChange={(event) =>
            onChange({ ...value, synthetic_confirmed: event.target.checked })
          }
        />
        <span>I confirm all entries are fictional synthetic data.</span>
      </label>
      <label className="consent-row">
        <input
          type="checkbox"
          required
          checked={value.consent_confirmed}
          onChange={(event) =>
            onChange({ ...value, consent_confirmed: event.target.checked })
          }
        />
        <span>
          I confirm explicit onboarding and processing consent for this
          synthetic scenario.
        </span>
      </label>
      <p className="field-help">
        Review both confirmations to enable planning. Changing a field clears
        them so you can confirm the updated details.
      </p>
      <button
        className="button button-primary"
        type="submit"
        disabled={
          busy || !value.synthetic_confirmed || !value.consent_confirmed
        }
      >
        {busy
          ? "Planning with private AI…"
          : correcting
            ? "Correct and replan"
            : "Prepare customer plan"}
      </button>
      <p className="form-footnote">
        Requested actions:{" "}
        {actions.map((action) => action.replaceAll("_", " ")).join(", ")}. This
        application does not send email.
      </p>
    </form>
  );
}
