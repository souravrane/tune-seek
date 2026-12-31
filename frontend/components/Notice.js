export default function Notice({ icon: Icon, title, children, className = "" }) {
  return (
    <div className={`card flex items-start gap-3 p-4 ${className}`}>
      <Icon size={20} className="mt-0.5 shrink-0" aria-hidden />
      <div>
        <p className="title-3">{title}</p>
        <p className="caption-2 mt-1 text-muted">{children}</p>
      </div>
    </div>
  );
}
