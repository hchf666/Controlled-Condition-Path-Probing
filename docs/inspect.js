// Inspect the same location in all three panels of the current example.
(() => {
  'use strict';
  const sample = document.getElementById('sample');
  const cases = document.getElementById('cases');
  const wide = matchMedia('(min-width: 980px)');
  const tools = document.createElement('div');
  tools.className = 'sample-tools';
  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.className = 'loupe-toggle';
  toggle.setAttribute('aria-controls', 'sample');
  toggle.setAttribute('aria-pressed', 'false');
  toggle.innerHTML = `<svg aria-hidden="true" viewBox="0 0 24 24">
    <circle cx="10" cy="10" r="7"/><path d="m15 15 6 6M7 10h6m-3-3v6"/>
  </svg><span></span><i aria-hidden="true"></i>`;
  cases.before(tools);
  tools.append(cases, toggle);

  let enabled = false, x = 0.5, y = 0.5;
  const clamp = n => Math.max(0, Math.min(1, n));

  function hide() {
    sample.classList.remove('loupe-visible');
  }

  function show(u, v) {
    x = clamp(u);
    y = clamp(v);
    sample.style.setProperty('--loupe-x', x * 100 + '%');
    sample.style.setProperty('--loupe-y', y * 100 + '%');
    sample.classList.add('loupe-visible');
  }

  function prepare() {
    // Reuse each original file. The candidate layer inherits --wipe from
    // its panel, so the split updates even during a keyboard adjustment.
    for (const panel of sample.querySelectorAll('.images .sampleimage, .images .wipe')) {
      if (panel.querySelector('.loupe')) continue;
      const lens = document.createElement('span');
      lens.className = 'loupe';
      lens.setAttribute('aria-hidden', 'true');
      const detail = document.createElement('span');
      detail.className = 'loupe-detail';
      for (const image of panel.querySelectorAll(':scope > img')) {
        const layer = document.createElement('span');
        layer.style.backgroundImage = 'url(' + JSON.stringify(image.src) + ')';
        detail.append(layer);
      }
      lens.append(detail);
      panel.append(lens);
    }
  }

  function setEnabled(value) {
    enabled = value;
    toggle.setAttribute('aria-pressed', String(value));
    sample.classList.toggle('loupe-enabled', value);
    if (!value) return hide();
    prepare();
    show(0.5, 0.5);
  }

  function refresh() {
    const zh = document.documentElement.lang.startsWith('zh');
    toggle.querySelector('span').textContent = zh ? '同步放大' : 'Linked zoom';
    toggle.title = zh
      ? '在任一图上移动指针，或聚焦此按钮后按方向键，同步放大三张图的对应区域（2 倍）。'
      : 'Move over any image or use the arrow keys on this button to inspect all three at 2×.';
    if (enabled) prepare();
    hide();
  }

  // The main page replaces the sample when either language or case changes.
  new MutationObserver(refresh).observe(sample, {childList: true});
  refresh();
  toggle.addEventListener('click', () => setEnabled(!enabled));
  wide.addEventListener('change', () => setEnabled(false));
  toggle.addEventListener('keydown', event => {
    if (!enabled || event.altKey || event.ctrlKey || event.metaKey) return;
    const step = event.shiftKey ? 0.1 : 0.02;
    const directions = {ArrowLeft: [-step, 0], ArrowRight: [step, 0],
                        ArrowUp: [0, -step], ArrowDown: [0, step], Home: [0.5 - x, 0.5 - y]};
    const delta = directions[event.key];
    if (!delta) return;
    event.preventDefault();
    show(x + delta[0], y + delta[1]);
  });

  function track(event) {
    if (!enabled) return;
    const panel = event.target.closest('.sampleimage, .wipe');
    if (!panel) return hide();
    const rect = panel.getBoundingClientRect();
    show((event.clientX - rect.left) / rect.width, (event.clientY - rect.top) / rect.height);
  }
  sample.addEventListener('pointermove', track, {passive: true});
  sample.addEventListener('pointerdown', track, {passive: true});
  sample.addEventListener('pointerleave', hide);
  sample.addEventListener('pointercancel', hide);
  tools.addEventListener('focusout', hide);
  document.addEventListener('keydown', event => {
    if (enabled && event.key === 'Escape' && !document.querySelector('dialog[open]')) setEnabled(false);
  });
})();
