type SectionPlaceholderProps = {
  title: string;
  summary: string;
};

export function SectionPlaceholder({ title, summary }: SectionPlaceholderProps) {
  return (
    <section className="section-placeholder">
      <h1>{title}</h1>
      <p>{summary}</p>
    </section>
  );
}
