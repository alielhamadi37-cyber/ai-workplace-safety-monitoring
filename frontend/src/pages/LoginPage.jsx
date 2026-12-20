import { useRef, useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";
import { useAuth } from "../auth/useAuth";
import BrandMark from "../components/layout/BrandMark";
import Icon from "../components/common/Icon";
import LoginTransition from "../components/auth/LoginTransition";
import siteImage from "../assets/login-site.jpg";

const checks = [
  { icon: "shield", label: "Helmet detection" },
  { icon: "worker", label: "Vest detection" },
  { icon: "eye", label: "Human review" },
];

function LoginPage() {
  const { user, authenticate, startSession } = useAuth();
  const photoRef = useRef(null);
  const [transition, setTransition] = useState(null);
  const navigate = useNavigate();
  const location = useLocation();
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [remember, setRemember] = useState(true);
  const [showPassword, setShowPassword] = useState(false);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(false);

  const redirectTo = location.state?.from && location.state.from !== "/login" ? location.state.from : "/dashboard";

  if (user && !transition) return <Navigate to={redirectTo} replace />;

  async function handleSubmit(event) {
    event.preventDefault();
    setError("");
    setLoading(true);
    try {
      const result = await authenticate(username.trim(), password);
      const rect = photoRef.current?.getBoundingClientRect();
      setTransition({ result, rect: rect && rect.width ? rect : null });
    } catch (err) {
      setError(
        err?.status === 401
          ? "Incorrect username or password."
          : "Cannot reach the server. Check that the backend is running.",
      );
      setLoading(false);
    }
  }

  function finishTransition() {
    navigate(redirectTo, { replace: true, state: { intro: true } });
    startSession(transition.result, remember);
  }

  return (
    <div className={`login ${transition ? "login--leaving" : ""}`}>
      {transition && (
        <LoginTransition
          image={siteImage}
          fromRect={transition.rect}
          username={transition.result.username}
          onDone={finishTransition}
        />
      )}
      <div className="login__card">
        <section className="login__visual" aria-hidden="true">
          <div className="login__brand">
            <BrandMark size={28} />
            <span>SiteGuard</span>
          </div>

          <div className="login__art">
            <div className="login__photo" ref={photoRef}>
              <img src={siteImage} alt="" />
              <span className="login__live"><span className="login__live-dot" />AI monitoring</span>
            </div>
            <div className="login__float">
              {checks.map((item) => (
                <div className="login__float-row" key={item.label}>
                  <span className="login__float-icon"><Icon name={item.icon} size={16} /></span>
                  <span className="login__float-label">{item.label}</span>
                  <Icon name="check" size={16} className="login__float-check" />
                </div>
              ))}
              <div className="login__float-bar">Alerts sent to the safety team</div>
            </div>
          </div>

          <div className="login__pitch">
            <h2>Keep every worker safe on site</h2>
            <p>The AI watches your cameras for missing helmets and vests. You review and decide.</p>
          </div>
        </section>

        <section className="login__panel">
          <form className="login__form" onSubmit={handleSubmit} noValidate>
            <div className="login__mobile-brand">
              <BrandMark size={28} />
              <span>SiteGuard</span>
            </div>

            <div className="login__heading">
              <h1>Welcome back to SiteGuard!</h1>
              <p>Sign in to your admin account</p>
            </div>

            <label className="field">
              <span className="field__label">Username</span>
              <input
                className="input"
                name="username"
                autoComplete="username"
                placeholder="admin"
                value={username}
                onChange={(event) => setUsername(event.target.value)}
                required
                autoFocus
              />
            </label>

            <label className="field">
              <span className="field__label">Password</span>
              <span className="login__password">
                <input
                  className="input"
                  name="password"
                  type={showPassword ? "text" : "password"}
                  autoComplete="current-password"
                  placeholder="••••••••"
                  value={password}
                  onChange={(event) => setPassword(event.target.value)}
                  required
                />
                <button
                  type="button"
                  className="login__toggle"
                  onClick={() => setShowPassword((value) => !value)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                  aria-pressed={showPassword}
                >
                  <Icon name={showPassword ? "eyeOff" : "eye"} size={18} />
                </button>
              </span>
            </label>

            <label className="login__remember">
              <input type="checkbox" checked={remember} onChange={(event) => setRemember(event.target.checked)} />
              Remember me
            </label>

            {error && (
              <div className="login__error" role="alert">
                <Icon name="info" size={16} />
                {error}
              </div>
            )}

            <button
              type="submit"
              className="ui-button ui-button--primary ui-button--large login__submit"
              disabled={loading || !username.trim() || !password}
              aria-busy={loading || undefined}
            >
              {loading && <span className="ui-button__spinner" aria-hidden="true" />}
              {loading ? "Signing in…" : "Login"}
            </button>

            <p className="login__note">
              <Icon name="shield" size={14} />
              Access restricted to site safety administrators.
            </p>
          </form>
        </section>
      </div>
    </div>
  );
}

export default LoginPage;
