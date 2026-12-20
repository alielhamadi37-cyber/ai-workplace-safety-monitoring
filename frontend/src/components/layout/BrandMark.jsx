/** SiteGuard logo mark: a shield split into four tiles, the top-left one cut out. */
function BrandMark({ size = 28 }) {
  return (
    <svg className="brand-mark" width={size} height={size} viewBox="0 0 28 28" aria-hidden="true">
      <rect x="2" y="2" width="11" height="11" rx="3" fill="var(--color-primary)" opacity="0.35" />
      <rect x="15" y="2" width="11" height="11" rx="3" fill="var(--color-primary)" />
      <rect x="2" y="15" width="11" height="11" rx="3" fill="var(--color-primary)" />
      <path d="M15 15h11v3.5c0 4-2.6 6.6-5.5 7.5-2.9-.9-5.5-3.5-5.5-7.5V15Z" fill="var(--color-text)" />
    </svg>
  );
}

export default BrandMark;
