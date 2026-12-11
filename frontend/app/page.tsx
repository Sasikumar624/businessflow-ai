export default function HomePage() {
  return (
    <main className="mx-auto flex min-h-screen w-full max-w-5xl flex-col justify-center px-6 py-16">
      <p className="mb-4 text-sm font-semibold uppercase tracking-[0.2em] text-teal-700">
        BusinessFlow AI
      </p>
      <h1 className="max-w-3xl text-4xl font-semibold tracking-tight text-slate-950 sm:text-5xl">
        Customer onboarding with human approval at every important step.
      </h1>
      <p className="mt-6 max-w-2xl text-lg leading-8 text-slate-600">
        This foundation will turn synthetic onboarding requests into reviewable
        plans, then wait for an authorized person before any sandbox actions
        run.
      </p>
      <p className="mt-10 inline-flex w-fit rounded-full border border-amber-300 bg-amber-50 px-4 py-2 text-sm font-medium text-amber-900">
        Foundation in progress
      </p>
    </main>
  );
}
