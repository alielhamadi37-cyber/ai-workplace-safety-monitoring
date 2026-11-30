function Card({ children, className = "", as: Element = "section", ...props }) {
  return (
    <Element className={`ui-card ${className}`.trim()} {...props}>
      {children}
    </Element>
  );
}

export function CardHeader({ title, description, action, className = "" }) {
  return (
    <div className={`ui-card__header ${className}`.trim()}>
      <div>
        {title && <h2 className="ui-card__title">{title}</h2>}
        {description && <p className="ui-card__description">{description}</p>}
      </div>
      {action}
    </div>
  );
}

export function CardBody({ children, className = "" }) {
  return <div className={`ui-card__body ${className}`.trim()}>{children}</div>;
}

export default Card;