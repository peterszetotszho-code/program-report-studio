export default function PageHeader({ eyebrow, title, description }) {
  return (
    <header className="page-head">
      {eyebrow && <p className="eyebrow">{eyebrow}</p>}
      <h1>{title}</h1>
      {description && <p className="page-desc">{description}</p>}
    </header>
  );
}
