(() => {
  const toggle = document.getElementById('menu-toggle');
  const backdrop = document.getElementById('backdrop');
  const mobile = window.matchMedia('(max-width: 767px)');
  let desktopHidden = false;
  try { desktopHidden = localStorage.getItem('onkobank-navigation-hidden') === 'true'; } catch (_) {}
  function setNavigation(hidden) {
    document.body.classList.toggle('nav-hidden', hidden);
    document.getElementById('navigation').inert = hidden;
    toggle.setAttribute('aria-expanded', String(!hidden));
    toggle.setAttribute('aria-label', hidden ? 'Show navigation' : 'Hide navigation');
    backdrop.hidden = hidden || !mobile.matches;
  }
  setNavigation(mobile.matches || desktopHidden);
  toggle.addEventListener('click', () => {
    const hidden = !document.body.classList.contains('nav-hidden');
    setNavigation(hidden);
    if (!mobile.matches) {
      desktopHidden = hidden;
      try { localStorage.setItem('onkobank-navigation-hidden', String(hidden)); } catch (_) {}
    }
  });
  backdrop.addEventListener('click', () => { setNavigation(true); toggle.focus(); });
  document.addEventListener('keydown', event => {
    if (event.key === 'Escape' && mobile.matches) { setNavigation(true); toggle.focus(); }
  });
  document.getElementById('navigation').addEventListener('keydown', event => {
    if (!mobile.matches || event.key !== 'Tab' || event.shiftKey) return;
    const links = document.querySelectorAll('#navigation a');
    if (document.activeElement === links[links.length - 1]) { event.preventDefault(); toggle.focus(); }
  });
  toggle.addEventListener('keydown', event => {
    if (mobile.matches && !document.body.classList.contains('nav-hidden') && event.key === 'Tab' && event.shiftKey) {
      event.preventDefault(); document.querySelector('#navigation a:last-child').focus();
    }
  });
  mobile.addEventListener('change', () => setNavigation(mobile.matches || desktopHidden));

  const form = document.getElementById('analysis-form');
  if (!form) return;
  const content = document.getElementById('results-content');
  const stale = document.getElementById('stale-notice');
  const initialSettings = JSON.stringify([...new FormData(form)]);
  form.addEventListener('input', () => {
    stale.hidden = content.dataset.hasResults !== 'true' ||
      initialSettings === JSON.stringify([...new FormData(form)]);
  });
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (!form.reportValidity()) return;
    const button = document.getElementById('run');
    const error = document.getElementById('error');
    const status = document.getElementById('status');
    button.disabled = true;
    error.hidden = true;
    status.textContent = 'Running analysis…';
    status.hidden = false;
    try {
      const response = await fetch('/api/v1/analyses', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          analysis: 'kaplan_meier', dataset: 'breast_clinical', filters: [],
          settings: { survival: 'os', follow_up_limit: null,
            grouping: { type: 'clinical', variable: new FormData(form).get('grouping') } }
        })
      });
      if (!response.ok) {
        const body = await response.json();
        throw new Error(body.message || 'Analysis failed. Please try again.');
      }
      const result = await response.json();
      const url = new URL(result.links.display, window.location.origin);
      if (url.origin !== window.location.origin) throw new Error('Unexpected result location.');
      window.location.assign(url.href);
    } catch (failure) {
      error.textContent = failure.message || 'Unable to reach the analysis service.';
      error.hidden = false;
      status.hidden = true;
      button.disabled = false;
    }
  });
})();
