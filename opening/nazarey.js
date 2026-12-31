// Nazarey's opening: an eye opens, looks around and blinks, and the blink becomes the logo. apps.py puts this in the place of Awazey's.
const $ = i => document.getElementById('in-' + i), HIT = 1.7, HOLD = 3.35, OUT = .5, c = $('c'), g = c.getContext('2d');
const clamp = (x, a = 0, b = 1) => Math.min(b, Math.max(a, x)), part = (t, a, b) => clamp((t - a) / (b - a));
const inn = x => x * x * x, out = x => 1 - (1 - x) ** 3, soft = x => x * x * (3 - 2 * x), far = x => 1 - (1 - x) ** 5;
const spring = (t, hz = 2.1, damp = 6.2) => t <= 0 ? 0 : 1 - Math.exp(-damp * t) * Math.cos(2 * Math.PI * hz * t);
// ---- the logo, in parts that can move ----
const SIZE = 156, UNIT = .105, LEFT = -(SIZE + 49 + 4065 * UNIT) / 2, REST = LEFT + SIZE / 2, FROM = LEFT + SIZE + 49;
$('mark').innerHTML = `<g transform="scale(${SIZE / 24}) translate(-12 -12)">${MARK}</g>`;
const eye = document.createElementNS('http://www.w3.org/2000/svg', 'g'), white = $('mark').querySelector('path[fill="#fff"]');
white.before(eye); eye.append(white, ...$('mark').querySelectorAll('g > circle[cy="12.300"]'));
$('word').innerHTML = WORD;
const letters = [...$('word').children].map((p, i) => {
  const x = +p.getAttribute('transform').match(/\(([-\d.]+)/)[1], box = document.createElementNS('http://www.w3.org/2000/svg', 'g');
  p.setAttribute('fill', i < 5 ? '#b6f23d' : '#f4f5f8'); p.removeAttribute('class'); p.setAttribute('transform', `scale(${UNIT})`);
  const light = p.cloneNode(); light.setAttribute('d', p.getAttribute('d')); light.setAttribute('fill', `url(#in-shine${i})`);
  const own = $('shine').cloneNode(true); own.id = 'in-shine' + i; $('shine').after(own);
  p.replaceWith(box); box.append(p, light); return {box, light, x: (x - 69) * UNIT};
});
$('by').innerHTML = `<g transform="translate(${FROM + (5 - 26) * UNIT} ${5 + 530.2 * UNIT}) scale(${.2798 * UNIT})">${BY}</g>`;
// ---- the eye: how far it is open, and where it looks ----
const lids = t => t < 1.44 ? clamp(spring(t - .34, 1.5, 7), 0, 1.12) : 1 - soft(part(t, 1.44, 1.6));
const looks = t => -soft(part(t, .84, .96)) + 2 * soft(part(t, 1.08, 1.22)) - soft(part(t, 1.3, 1.42));
function fit() { const d = Math.min(devicePixelRatio || 1, 2); c.width = innerWidth * d; c.height = innerHeight * d; }
let now = 0;
/** One moment. t is the time since the start, gone is how far the leaving has come, 0 to 1. */
function draw(t, gone = 0, alive = 0) {
  now = t;
  const k = Math.min(c.width / 1000, c.height / 600);
  g.setTransform(1, 0, 0, 1, 0, 0); g.clearRect(0, 0, c.width, c.height); g.translate(c.width / 2, c.height / 2); g.scale(k, k);
  const gather = inn(part(t, 1.36, HIT)), hit = t - HIT, slide = far(part(t, HIT + .16, HIT + .86)), at = REST * slide;
  // light behind everything: it swells with the voice, flashes when the logo lands, and stays as a glow
  const glow = Math.max(.16 * Math.min(1, lids(t)) + .12 * part(t, .1, .5) * (t < HIT), hit > 0 ? .1 + .5 * Math.exp(-hit * 4.2) : 0);
  const r = 330 + 150 * (hit > 0 ? out(clamp(hit / .5)) : 0), l = g.createRadialGradient(at * .6, 0, 0, at * .6, 0, r);
  l.addColorStop(0, `rgba(182,242,61,${.5 * glow})`); l.addColorStop(.45, `rgba(120,200,70,${.16 * glow})`); l.addColorStop(1, 'rgba(120,200,70,0)');
  g.fillStyle = l; g.fillRect(-r + at * .6, -r, 2 * r, 2 * r);
  if (t < HIT) {
    const line = far(part(t, .1, .42)), near = 1 - gather, size = .46 + .54 * near, wide = 178 * line * size, high = 84 * lids(t) * size, look = looks(t) * 50 * size;
    if (line > 0) {
      const lens = h => { g.beginPath(); g.moveTo(-wide, 0); g.quadraticCurveTo(-wide * .52, -h * 1.12, 0, -h * 1.12); g.quadraticCurveTo(wide * .52, -h * 1.12, wide, 0); g.quadraticCurveTo(wide * .52, h * 1.12, 0, h * 1.12); g.quadraticCurveTo(-wide * .52, h * 1.12, -wide, 0); g.closePath(); };
      g.save(); g.lineJoin = 'round'; lens(Math.max(high, .5)); g.lineWidth = 7; const lime = 1 - soft(part(high, 4, 40)); // a line of light first, then the white of the eye
      g.strokeStyle = g.fillStyle = `rgb(${255 - 73 * lime | 0},${255 - 13 * lime | 0},${255 - 194 * lime | 0})`; g.stroke(); g.fill(); g.clip();
      if (high > 4) {
        const wideOpen = .82 + .18 * part(t, .5, .8);
        g.fillStyle = '#20262f'; g.beginPath(); g.arc(look, 0, 62 * size * wideOpen, 0, 7); g.fill();
        g.fillStyle = '#b6f23d'; g.beginPath(); g.arc(look * 1.05, 0, 39 * size * wideOpen, 0, 7); g.fill();
        g.fillStyle = 'rgba(255,255,255,.85)'; g.beginPath(); g.arc(look * 1.05 + 13 * size, -14 * size, 8 * size, 0, 7); g.fill();
      }
      g.restore();
    }
  } else {
    // light goes out from the logo
    for (const [w, span, wide, strong] of [[0, .9, 420, .75], [.1, 1, 330, .4]]) {
      const p = part(hit, w, w + span); if (!p || p >= 1) continue;
      g.lineWidth = 5 * (1 - p) + .5; g.strokeStyle = `rgba(182,242,61,${strong * (1 - p) ** 1.6})`;
      g.beginPath(); g.arc(at, 0, SIZE / 2 + wide * out(p), 0, 7); g.stroke();
    }
    if (alive > 0) for (let q = 0; q < 2; q++) { // still waiting for the app: a slow, quiet pulse
      const p = (alive / 1.8 + q / 2) % 1; g.lineWidth = 1.6; g.strokeStyle = `rgba(182,242,61,${.3 * Math.sin(Math.PI * p) * clamp(alive)})`;
      g.beginPath(); g.arc(at, 0, SIZE / 2 + 34 * p, 0, 7); g.stroke();
    }
  }
  const pop = hit > 0 ? .5 + .5 * spring(hit, 1.75, 7.5) : 0;
  $('mark').setAttribute('transform', `translate(${at} 0) scale(${Math.max(pop, .001)})`);
  $('mark').style.opacity = hit > 0 ? 1 : 0;
  // the blink opens again, now inside the logo
  const open = clamp(spring(hit - .02, 1.7, 8), .04, 1.2); eye.setAttribute('transform', `translate(12 12.3) scale(1 ${open}) translate(-12 -12.3)`);
  letters.forEach(({box, light, x}, i) => {
    const p = part(t, HIT + .24 + i * .058, HIT + .86 + i * .058), e = far(p);
    box.setAttribute('transform', `translate(${(FROM + x) * e + (at + 20) * (1 - e)} ${5 + 34 * UNIT}) scale(${.55 + .45 * e})`);
    box.style.opacity = soft(clamp(p * 2.2 - .25));
  });
  const run = part(t, 2.5, 3.2); letters.forEach(({x}, i) => $('shine' + i).setAttribute('gradientTransform', `scale(${1 / UNIT}) translate(${-420 + 840 * soft(run) - x - FROM} 0)`));
  letters.forEach(({light}) => light.style.opacity = run > 0 && run < 1 ? 1 : 0);
  const name = out(part(t, 2.55, 3.05)); $('by').style.opacity = .82 * name; $('by').setAttribute('transform', `translate(0 ${9 * (1 - name)})`);
  $('lock').setAttribute('transform', `scale(${1 + .03 * part(t, HIT, HOLD) + .34 * inn(gone)})`);
  all.style.opacity = 1 - soft(gone);
}
