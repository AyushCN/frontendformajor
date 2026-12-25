import s from "./landing.module.css";

// Deterministic broken ridgelines at three scales keep the initial HTML stable.
function slope(y: number[], x: number) {
  const t = (x * (y.length - 1)) / 600;
  const i = Math.min(Math.floor(t), y.length - 2);
  return Math.round(
    y[i] +
      (y[i + 1] - y[i]) * (t - i) +
      Math.sin(x * 0.123) * 3 +
      Math.sin(x * 0.49) * 1.7 +
      Math.sin(x * 0.039) * 5,
  );
}
const ridges = [
  [282, 241, 245, 191, 231, 211, 273, 242, 276, 224, 246, 193, 211],
  [264, 294, 312, 283, 315, 262, 246, 204, 238, 281, 295, 259, 279],
  [370, 340, 288, 252, 298, 339, 364, 336, 309, 362, 332, 322, 290],
  [304, 345, 396, 398, 424, 453, 415, 392, 363, 386, 405, 377, 351],
  [433, 452, 494, 512, 486, 467, 441, 424, 375],
  [407, 462, 488, 537, 562, 562, 543, 518, 501],
  [538, 580, 613, 631, 602, 565, 530],
  [566, 609, 654, 704, 728, 677, 663],
  [727, 755, 785, 749, 700, 656, 579],
];
function ridge(y: number[], index: number) {
  const count = index > 4 ? 100 : 150;
  let path = "M0 900";
  for (let i = 0; i <= count; i++) {
    const x = (i * 600) / count;
    const height = slope(y, x);
    path += "L" + x + " " + height;
    if (index >= 4) {
      const size = Math.round(
        (index - 3) ** 1.85 * (0.4 + Math.sin(i * 47 + index) ** 4) * 2,
      );
      path += "l2 -" + size + " 3 " + size;
    }
  }
  return path + "V900Z";
}
export default function Landscape() {
  return (
    <svg
      viewBox="0 0 600 900"
      preserveAspectRatio="xMidYMin slice"
      role="img"
      aria-label="Sunset above successive mountain ridges and pine forests"
    >
      <defs>
        <linearGradient id="sky" x2="0" y2="1">
          <stop stopColor="var(--sky)" />
          <stop offset="0.4" stopColor="var(--horizon)" />
        </linearGradient>
        <linearGradient id="fog" x2="0" y2="1">
          <stop stopColor="#ffebc9" stopOpacity="0" />
          <stop offset=".6" stopColor="#ffebc9" stopOpacity=".52" />
          <stop offset="1" stopColor="#ffebc9" stopOpacity="0" />
        </linearGradient>
        <path
          id="pine"
          d="M0 0 -4 0 -4 -31 -39 -26 -22 -44 -32 -41 -12 -67 -29 -58 -9 -86 -22 -79 -7 -105 -17 -99 -5 -126 -10 -122 0 -158 9 -121 5 -123 18 -97 8 -104 22 -78 9 -85 28 -55 13 -64 35 -39 22 -45 41 -25 4 -31 4 0Z"
        />
        <filter id="grain">
          <feTurbulence
            type="fractalNoise"
            baseFrequency=".66"
            numOctaves="2"
            stitchTiles="stitch"
          />
        </filter>
      </defs>
      <path d="M0 0H600V900H0Z" fill="url(#sky)" />
      <g className={s.panorama}>
        <g className={s.clouds} fill="#ffe3bd" opacity=".38">
          <path d="M-60 96q112 -27 178 2l136 7H-60ZM300 179q99 -14 151 -9 99 -34 223 -19v29Z" />
          <path d="M80 152q54 -13 114 -4l110 6Z" />
        </g>
        <g className={s.disc}>
          <circle cx="398" cy="191" r="72" fill="#fff2c5" />
          <circle
            className={s.light}
            cx="398"
            cy="191"
            r="89"
            fill="#fff2c5"
            opacity=".2"
          />
        </g>
        <path
          d="M112 106q8 -1 14 6 4 -8 12 -10m13 -12q7 0 11 5 3 -6 10 -7m-7 36q6 -1 10 4 3 -6 10 -6"
          fill="none"
          stroke="var(--hill5)"
          strokeWidth="2.5"
        />
        {ridges.map((y, index) => (
          <g
            key={index}
            fill={`var(--hill${index})`}
            className={index === 2 ? s.far : index === 5 ? s.near : undefined}
          >
            <path d={ridge(y, index)} />
            {index === 2 && (
              <path
                d="M150 250 125 305 67 364 94 354 149 286 163 293 174 287Z"
                fill="#fff4ce"
                opacity=".34"
              />
            )}
            {(index === 3 || index === 5) && (
              <ellipse
                className={s.mist}
                cx={index === 3 ? 270 : 440}
                cy={index === 3 ? 458 : 552}
                rx="428"
                ry="65"
                fill="url(#fog)"
              />
            )}
            {index >= 6 &&
              Array.from({ length: index === 8 ? 22 : 42 }, (_, i) => {
                const x = Math.round((i * 600) / (index === 8 ? 21 : 41));
                const k =
                  (0.25 + 0.75 * Math.sin(i * 43 + index) ** 4) *
                  (0.24 + (index - 6) * 0.22) *
                  (1 + Math.abs(x - 300) / 290);
                return (
                  <use
                    href="#pine"
                    key={i}
                    transform={`translate(${x} ${slope(y, x) + 13}) scale(${k.toFixed(2)})`}
                  />
                );
              })}
          </g>
        ))}
      </g>
      <path filter="url(#grain)" opacity=".16" d="M0 0H600V900H0Z" />
    </svg>
  );
}
