import { useEffect, useLayoutEffect, useRef, useState } from "react";
import Icon from "../common/Icon";

/*
 * Plays after a successful sign-in:
 *   1. the site photo grows from its card to the whole screen (we "enter" the camera),
 *   2. a camera HUD appears: REC, timestamp, scan line, then a detection box on each worker,
 *   3. "Access granted", then the lens iris closes and the app opens behind it.
 */

// Image is 3:4. Worker boxes as fractions of the image (left, top, width, height).
const IMAGE_RATIO = 3 / 4;
const FOCUS_Y = 0.7;
const workers = [
  { id: "W-01", box: [0.178, 0.642, 0.09, 0.19] },
  { id: "W-02", box: [0.266, 0.647, 0.092, 0.19] },
  { id: "W-03", box: [0.416, 0.645, 0.096, 0.192] },
  { id: "W-04", box: [0.519, 0.652, 0.092, 0.188] },
];

const TIMELINE = { zoom: 0, hud: 650, boxes: 1050, granted: 2050, iris: 2750, done: 3350 };

function coverFrame(width, height) {
  // Same as object-fit: cover, but keeps the workers (FOCUS_Y) in view.
  const imgW = Math.max(width, height * IMAGE_RATIO);
  const imgH = imgW / IMAGE_RATIO;
  const left = (width - imgW) / 2;
  const top = Math.min(0, Math.max(height - imgH, height / 2 - FOCUS_Y * imgH));
  return { left, top, width: imgW, height: imgH };
}

function formatStamp(date) {
  const pad = (n) => String(n).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}  ${pad(date.getHours())}:${pad(date.getMinutes())}:${pad(date.getSeconds())}`;
}

function LoginTransition({ image, fromRect, username, onDone }) {
  const [frame, setFrame] = useState(() => coverFrame(window.innerWidth, window.innerHeight));
  const [now, setNow] = useState(() => new Date());
  const doneRef = useRef(onDone);

  useLayoutEffect(() => {
    doneRef.current = onDone;
  });

  useEffect(() => {
    const reduced = window.matchMedia?.("(prefers-reduced-motion: reduce)").matches;
    const finish = setTimeout(() => doneRef.current(), reduced ? 400 : TIMELINE.done);
    const clock = setInterval(() => setNow(new Date()), 1000);
    const onResize = () => setFrame(coverFrame(window.innerWidth, window.innerHeight));
    window.addEventListener("resize", onResize);
    return () => {
      clearTimeout(finish);
      clearInterval(clock);
      window.removeEventListener("resize", onResize);
    };
  }, []);

  const vw = window.innerWidth;
  const vh = window.innerHeight;
  const start = fromRect || { left: vw * 0.25, top: vh * 0.25, width: vw * 0.5, height: vh * 0.5 };
  const style = {
    "--from-top": `${start.top}px`,
    "--from-left": `${start.left}px`,
    "--from-right": `${vw - start.left - start.width}px`,
    "--from-bottom": `${vh - start.top - start.height}px`,
    "--t-hud": `${TIMELINE.hud}ms`,
    "--t-boxes": `${TIMELINE.boxes}ms`,
    "--t-granted": `${TIMELINE.granted}ms`,
    "--t-iris": `${TIMELINE.iris}ms`,
  };

  return (
    <div className="cam-transition" style={style} role="status" aria-live="polite">
      <span className="sr-only">Signed in. Opening SiteGuard…</span>

      <div className="cam-transition__scene" aria-hidden="true">
        <div
          className="cam-transition__frame"
          style={{ left: frame.left, top: frame.top, width: frame.width, height: frame.height }}
        >
          <img src={image} alt="" />
          {workers.map((worker, index) => {
            const [x, y, w, h] = worker.box;
            return (
              <div
                key={worker.id}
                className="cam-box"
                style={{
                  left: `${x * 100}%`,
                  top: `${y * 100}%`,
                  width: `${w * 100}%`,
                  height: `${h * 100}%`,
                  "--delay": `calc(var(--t-boxes) + ${index * 160}ms)`,
                }}
              >
                <span className="cam-box__corner cam-box__corner--tl" />
                <span className="cam-box__corner cam-box__corner--tr" />
                <span className="cam-box__corner cam-box__corner--bl" />
                <span className="cam-box__corner cam-box__corner--br" />
                <span className="cam-box__label">
                  {worker.id}
                  <span className="cam-box__tag"><Icon name="check" size={11} /> Helmet</span>
                  <span className="cam-box__tag"><Icon name="check" size={11} /> Vest</span>
                </span>
              </div>
            );
          })}
        </div>

        <div className="cam-hud">
          <span className="cam-hud__corner cam-hud__corner--tl" />
          <span className="cam-hud__corner cam-hud__corner--tr" />
          <span className="cam-hud__corner cam-hud__corner--bl" />
          <span className="cam-hud__corner cam-hud__corner--br" />
          <div className="cam-hud__top">
            <span className="cam-hud__rec"><span className="cam-hud__rec-dot" />REC</span>
            <span>CAM 01 · Site entrance</span>
          </div>
          <div className="cam-hud__right">
            <span>YOLO11n · EXP04</span>
            <span>5 FPS</span>
          </div>
          <div className="cam-hud__bottom">
            <span>{formatStamp(now)}</span>
            <span className="cam-hud__count">4 workers · 0 violations</span>
          </div>
          <div className="cam-hud__scan" />
          <div className="cam-hud__reticle" />
        </div>

        <div className="cam-granted">
          <span className="cam-granted__icon"><Icon name="check" size={22} /></span>
          <div>
            <div className="cam-granted__title">Access granted</div>
            <div className="cam-granted__sub">Welcome, {username}</div>
          </div>
        </div>
      </div>

      <div className="iris-curtain iris-curtain--close" aria-hidden="true" />
    </div>
  );
}

export default LoginTransition;
