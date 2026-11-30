
function Alert({ type = "info", title, children }) {
  return (
    <div className={`ui-alert ui-alert--${type}`} role={type === "info" ? "status" : "alert"}>
      <div className="ui-alert__content">
        {title && <strong className="ui-alert__title">{title}</strong>}
        <div>{children}</div>
      </div>
    </div>
  );
}

export default Alert;
