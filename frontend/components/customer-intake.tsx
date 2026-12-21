import type { FormEvent } from "react";
import type { CustomerIntake as Intake } from "../lib/types";

export function CustomerIntake({
  value,
  busy,
  correcting,
  onChange,
  onSubmit,
}: {
  value: Intake;
  busy: boolean;
  correcting: boolean;
  onChange: (next: Intake) => void;
  onSubmit: (event: FormEvent<HTMLFormElement>) => void;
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
    <form className="stack-form request-form" onSubmit={onSubmit}>
      <p>
        Private live planning uses your entries. Use fictional details and an
        email ending in .test. Nothing is written to business tables until a
        separate approver approves the exact plan.
      </p>
      <label htmlFor="company-name">Company name</label>
      <input
        id="company-name"
        required
        minLength={2}
        maxLength={120}
        value={value.company_name}
        onChange={(event) => change("company_name", event.target.value)}
      />
      <label htmlFor="contact-name">Contact name</label>
      <input
        id="contact-name"
        required
        minLength={2}
        maxLength={100}
        value={value.contact_name}
        onChange={(event) => change("contact_name", event.target.value)}
      />
      <label htmlFor="contact-email">Synthetic contact email (.test)</label>
      <input
        id="contact-email"
        type="email"
        required
        pattern=".+@.+\.test"
        maxLength={254}
        value={value.contact_email}
        onChange={(event) => change("contact_email", event.target.value)}
      />
      <label htmlFor="request-text">Onboarding request (optional)</label>
      <textarea
        id="request-text"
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
        Requested actions: customer record, sandbox CRM record, welcome-email
        draft. This application does not send email.
      </p>
    </form>
  );
}
