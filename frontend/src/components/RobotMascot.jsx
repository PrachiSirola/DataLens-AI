/**
 * Green robot mascot, 10s loop: floats and waves "Hi!", turns its head to read
 * a chat on a phone, then turns back. Keyframes (.rm-*) live in styles/index.css
 * and are disabled under prefers-reduced-motion.
 */
export default function RobotMascot({ className = "w-80 h-56" }) {
  return (
    <div className={className}>
      <svg viewBox="0 0 320 220" fill="none" xmlns="http://www.w3.org/2000/svg" className="w-full h-full" aria-hidden="true">
        <defs>
          <linearGradient id="rm-screen" x1="0" y1="0" x2="0" y2="1">
            <stop offset="0" stopColor="#34d399" />
            <stop offset="1" stopColor="#047857" />
          </linearGradient>
          <clipPath id="rm-clip"><rect x="210" y="54" width="62" height="122" rx="6" /></clipPath>
        </defs>

        <ellipse className="rm-shadow" cx="100" cy="210" rx="50" ry="8" fill="#a7f3d0" />

        {/* Spinning gear */}
        <g className="rm-gear" opacity="0.7">
          <circle cx="24" cy="176" r="10" stroke="#6ee7b7" strokeWidth="6" strokeDasharray="5 4" />
          <circle cx="24" cy="176" r="4" fill="#a7f3d0" />
        </g>

        {/* Phone */}
        <rect x="205" y="48" width="72" height="140" rx="10" fill="white" filter="drop-shadow(0 4px 8px rgba(5,150,105,0.18))" />
        <rect x="210" y="54" width="62" height="122" rx="6" fill="url(#rm-screen)" />
        <circle cx="241" cy="182" r="3" fill="#059669" />
        <g clipPath="url(#rm-clip)">
          {/* idle typing bubble */}
          <g className="rm-f rm-idle">
            <rect x="226" y="108" width="30" height="16" rx="8" fill="#064e3b" />
            <rect x="232" y="114" width="12" height="2.5" rx="1.2" fill="white" />
            <rect x="247" y="114" width="5" height="2.5" rx="1.2" fill="white" />
          </g>
          {/* messages scroll up as they arrive */}
          <g className="rm-f rm-msg1">
            <rect x="216" y="78" width="46" height="20" rx="10" fill="white" />
            <rect x="223" y="86" width="26" height="3" rx="1.5" fill="#10b981" />
          </g>
          <g className="rm-f rm-msg2">
            <rect x="226" y="104" width="40" height="20" rx="10" fill="#d1fae5" />
            <rect x="233" y="112" width="22" height="3" rx="1.5" fill="#059669" />
          </g>
          <g className="rm-f rm-msg3">
            <rect x="216" y="104" width="46" height="20" rx="10" fill="white" />
            <rect x="223" y="112" width="30" height="3" rx="1.5" fill="#10b981" />
          </g>
        </g>

        {/* Robot */}
        <g className="rm-f rm-float">
          <g className="rm-f rm-body">
            {/* Antenna */}
            <line x1="100" y1="32" x2="100" y2="52" stroke="#34d399" strokeWidth="3" strokeLinecap="round" />
            <circle className="rm-antenna" cx="100" cy="27" r="6" fill="#34d399" />
            <circle cx="100" cy="27" r="3" fill="#6ee7b7" />

            {/* Ears */}
            <g className="rm-f rm-ear-l"><rect x="42" y="72" width="14" height="24" rx="6" fill="#10b981" /></g>
            <rect x="144" y="72" width="14" height="24" rx="6" fill="#10b981" />

            {/* Head */}
            <g className="rm-f rm-head-sq">
              <rect x="55" y="52" width="90" height="70" rx="22" fill="#10b981" />
              <rect x="60" y="57" width="80" height="60" rx="18" fill="#34d399" />
            </g>
            {/* Face turns toward phone */}
            <g className="rm-f rm-turn">
              <ellipse className="rm-eye" cx="82" cy="82" rx="13" ry="14" fill="white" />
              <ellipse className="rm-eye" cx="118" cy="82" rx="13" ry="14" fill="white" />
              <ellipse cx="85" cy="84" rx="6" ry="7" fill="#064e3b" />
              <ellipse cx="121" cy="84" rx="6" ry="7" fill="#064e3b" />
              <circle cx="87" cy="81" r="2.5" fill="white" />
              <circle cx="123" cy="81" r="2.5" fill="white" />
              <path d="M88 96 Q100 106 112 96" stroke="#064e3b" strokeWidth="2.5" strokeLinecap="round" fill="none" />
              <ellipse cx="70" cy="93" rx="6" ry="4" fill="#6ee7b7" opacity="0.5" />
              <ellipse cx="130" cy="93" rx="6" ry="4" fill="#6ee7b7" opacity="0.5" />
            </g>

            {/* Body */}
            <rect x="65" y="126" width="70" height="55" rx="16" fill="#10b981" />
            <rect x="70" y="131" width="60" height="45" rx="12" fill="#34d399" />
            <rect x="82" y="140" width="36" height="24" rx="6" fill="#064e3b" opacity="0.15" />
            <rect x="88" y="155" width="5" height="6" rx="1" fill="#ecfdf5" />
            <rect x="95" y="150" width="5" height="11" rx="1" fill="#ecfdf5" />
            <rect x="102" y="147" width="5" height="14" rx="1" fill="#ecfdf5" />
            <rect x="109" y="152" width="5" height="9" rx="1" fill="#ecfdf5" />

            {/* Legs */}
            <rect x="80" y="180" width="14" height="18" rx="6" fill="#10b981" />
            <rect x="106" y="180" width="14" height="18" rx="6" fill="#10b981" />
            <rect x="74" y="194" width="24" height="10" rx="5" fill="#059669" />
            <rect x="102" y="194" width="24" height="10" rx="5" fill="#059669" />

            {/* Left arm: gentle flap */}
            <g className="rm-f rm-arm-l">
              <rect x="40" y="132" width="22" height="12" rx="6" fill="#10b981" />
              <circle cx="38" cy="138" r="7" fill="#34d399" />
            </g>

            {/* Right arm: waves, then points at the phone */}
            <g className="rm-f rm-arm-r">
              <rect x="132" y="102" width="12" height="36" rx="6" fill="#10b981" />
              <circle cx="138" cy="98" r="9" fill="#34d399" />
            </g>

            {/* "Hi!" bubble */}
            <g className="rm-f rm-hi">
              <rect x="150" y="34" width="44" height="28" rx="14" fill="white" filter="drop-shadow(0 2px 4px rgba(0,0,0,0.1))" />
              <path d="M156 60 l-4 8 l12 -6z" fill="white" />
              <text x="172" y="53" textAnchor="middle" fontSize="15" fontWeight="700" fill="#059669" fontFamily="Inter, sans-serif">Hi!</text>
            </g>
          </g>
        </g>
      </svg>
    </div>
  );
}
