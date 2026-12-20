export function Section({
  id,
  title,
  children,
}: {
  id?: string;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <section id={id} className="mx-auto w-full max-w-5xl space-y-6 px-4 py-14" aria-labelledby={`${id ?? title}-h`}>
      <h2 id={`${id ?? title}-h`} className="text-xl font-semibold tracking-tight md:text-2xl">{title}</h2>
      {children}
    </section>
  );
}
