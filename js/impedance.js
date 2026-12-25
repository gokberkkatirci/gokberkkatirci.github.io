// Impedance explorer on the home page. The circuit is the simulated automotive cell of the
// chip-level EIS article: inductance, series resistance, surface film (SEI) and charge
// transfer with diffusion. Resistances follow Arrhenius laws around 25 °C.
const BOLTZMANN = 8.617e-5; // eV/K
const T_REF = 298.15;
const CELL = { L: 60e-9, Rs: 0.6e-3, Rsei: 0.15e-3, Rct: 0.55e-3, sigma: 0.11e-3 };
const ENERGY = { Rs: 0.15, Rsei: 0.5, Rct: 0.6, sigma: 0.175 }; // eV
const N_SEI = 0.85;
const N_CT = 0.88;
const Q_SEI = 1 / (CELL.Rsei * (2 * Math.PI * 250) ** N_SEI);
const Q_CT = 1 / (CELL.Rct * (2 * Math.PI * 6) ** N_CT);

const F_MAX = 1000;
const DECADES = 5; // 1 kHz down to 10 mHz
const POINTS = 260;

// Plot geometry, shared with the static curves in index.html
// Square plot: 3.9 mΩ along both axes
const X0 = 34, Y0 = 8, SCALE = 91.3, IM_MAX = 2.3;
const px = (z) => [X0 + z.re * 1e3 * SCALE, Y0 + (IM_MAX + z.im * 1e3) * SCALE];

// R parallel to a constant-phase element: z / (1 + z Q (jw)^n)
function withCpe(z, q, n, w) {
  const m = q * w ** n;
  const y = { re: m * Math.cos((n * Math.PI) / 2), im: m * Math.sin((n * Math.PI) / 2) };
  const d = { re: 1 + z.re * y.re - z.im * y.im, im: z.re * y.im + z.im * y.re };
  const s = d.re ** 2 + d.im ** 2;
  return { re: (z.re * d.re + z.im * d.im) / s, im: (z.im * d.re - z.re * d.im) / s };
}

function impedance(f, celsius) {
  const w = 2 * Math.PI * f;
  const at = (key) => CELL[key] * Math.exp((ENERGY[key] / BOLTZMANN) * (1 / (celsius + 273.15) - 1 / T_REF));
  const warburg = at('sigma') / Math.sqrt(w);
  const film = withCpe({ re: at('Rsei'), im: 0 }, Q_SEI, N_SEI, w);
  const transfer = withCpe({ re: at('Rct') + warburg, im: -warburg }, Q_CT, N_CT, w);
  return { re: at('Rs') + film.re + transfer.re, im: w * CELL.L + film.im + transfer.im };
}

const frequencyAt = (position) => F_MAX * 10 ** (-DECADES * position); // 0…1, left to right

const REGIONS = {
  fast: ['Wires, contacts and electrolyte.', 'Their resistance and inductance respond at once. Temperature changes this part only a little.'],
  mid: ['Reactions at the electrode surface.', 'Charge transfer and the surface film. This arc grows quickly when the cell gets cold.'],
  slow: ['Lithium diffusion in the electrodes.', 'The slowest process, and the one that costs measurement time.'],
};

function formatFrequency(f) {
  if (f >= 999) return '1 kHz';
  if (f >= 0.0995) return `${Number(f.toPrecision(2))} Hz`;
  return `${Number((f * 1000).toPrecision(2))} mHz`;
}

function formatTime(seconds) {
  if (seconds < 1) return `${Number((seconds * 1000).toPrecision(2))} ms`;
  if (seconds < 100) return `${Number(seconds.toPrecision(2))} s`;
  return `${(seconds / 60).toFixed(1).replace('.0', '')} min`;
}

export function initImpedance() {
  const root = document.getElementById('eis');
  if (!root) return;
  const get = (id) => document.getElementById(id);
  const frequency = get('eis-frequency');
  const temperature = get('eis-temperature');
  const curves = { fast: get('eis-fast'), mid: get('eis-mid'), slow: get('eis-slow') };
  const marker = get('eis-marker');
  const vector = get('eis-vector');
  let spectrum;

  function drawSpectrum() {
    const celsius = Number(temperature.value);
    const points = Array.from({ length: POINTS + 1 }, (_, i) => impedance(frequencyAt(i / POINTS), celsius));
    // The fast part ends where the reactance changes sign; the slow part starts at the
    // valley after the arc.
    const zero = points.findIndex((z) => z.im <= 0);
    let top = zero;
    while (top < POINTS && points[top + 1].im <= points[top].im) top += 1;
    let valley = top;
    while (valley < POINTS && points[valley + 1].im >= points[valley].im) valley += 1;

    const path = (from, to) => points.slice(from, to + 1)
      .map((z, i) => `${i ? 'L' : 'M'}${px(z).map((v) => v.toFixed(1)).join(' ')}`).join('');
    curves.fast.setAttribute('d', path(0, zero));
    curves.mid.setAttribute('d', path(zero, valley));
    curves.slow.setAttribute('d', path(valley, POINTS));
    spectrum = { celsius, zero: zero / POINTS, valley: valley / POINTS };
    frequency.style.setProperty('--a', `${spectrum.zero * 100}%`);
    frequency.style.setProperty('--b', `${spectrum.valley * 100}%`);
    get('eis-temperature-value').textContent = `${celsius} °C`;
    temperature.setAttribute('aria-valuetext', `${celsius} degrees Celsius`);
  }

  function drawPoint() {
    const position = Number(frequency.value);
    const f = frequencyAt(position);
    const z = impedance(f, spectrum.celsius);
    const [x, y] = px(z);
    marker.setAttribute('cx', x);
    marker.setAttribute('cy', y);
    vector.setAttribute('x2', x);
    vector.setAttribute('y2', y);

    const region = position < spectrum.zero ? 'fast' : position < spectrum.valley ? 'mid' : 'slow';
    root.dataset.region = region;
    get('eis-process-name').textContent = REGIONS[region][0];
    get('eis-process-text').textContent = REGIONS[region][1];

    const magnitude = Math.hypot(z.re, z.im) * 1e3;
    const phase = (Math.atan2(z.im, z.re) * 180) / Math.PI;
    get('eis-frequency-value').textContent = formatFrequency(f);
    get('eis-magnitude').textContent = `${magnitude.toFixed(2)} mΩ`;
    get('eis-phase').textContent = `${phase.toFixed(1).replace('-', '−')}°`;
    get('eis-time').textContent = formatTime(3 / f);
    frequency.setAttribute('aria-valuetext', `${formatFrequency(f)}, ${REGIONS[region][0]}`);
  }

  let animation = 0;
  const stop = () => cancelAnimationFrame(animation);
  temperature.addEventListener('input', () => { stop(); drawSpectrum(); drawPoint(); });
  frequency.addEventListener('input', () => { stop(); drawPoint(); });

  drawSpectrum();
  drawPoint();

  // One sweep from high to low frequency when the page opens
  if (window.matchMedia('(prefers-reduced-motion: reduce)').matches || window.scrollY > 200) return;
  const target = Number(frequency.value);
  const start = performance.now();
  const sweep = (now) => {
    const t = Math.min(1, (now - start) / 1600);
    frequency.value = target * (1 - (1 - t) ** 3);
    drawPoint();
    if (t < 1) animation = requestAnimationFrame(sweep);
  };
  animation = requestAnimationFrame(sweep);
}

initImpedance();
