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
  const button = document.getElementById('run');
  const content = document.getElementById('results-content');
  const status = document.getElementById('status');
  const error = document.getElementById('error');
  const stale = document.getElementById('stale-notice');
  let completedSettings = content.dataset.hasResults === 'true' ? JSON.stringify([...new FormData(form)]) : null;
  form.addEventListener('input', () => {
    stale.hidden = completedSettings === null || completedSettings === JSON.stringify([...new FormData(form)]);
  });
  async function readResponse(response) {
    if (!response.ok) {
      let message = 'The analysis could not be completed. Please try again.';
      try { const data = await response.json(); message = data.message || message; } catch (_) {}
      throw new Error(message);
    }
    return response;
  }
  form.addEventListener('submit', async event => {
    event.preventDefault();
    if (button.disabled || !form.reportValidity()) return;
    const data = new FormData(form);
    const limit = data.get('follow_up_limit');
    let unsupportedSetting = '';
    if (data.get('survival') !== 'os') {
      unsupportedSetting = 'Relapse free survival is not available yet.';
    } else if (data.get('cox_regression')) {
      unsupportedSetting = 'Cox regression is not available yet. Reload the page to run Kaplan-Meier analysis without Cox regression.';
    } else if (limit !== '') {
      unsupportedSetting = 'Follow-up thresholds in months require confirmation of the source time unit. Select All to run the analysis.';
    }
    if (unsupportedSetting) {
      error.textContent = unsupportedSetting;
      error.hidden = false;
      return;
    }
    if (limit !== '' && (!Number.isFinite(Number(limit)) || Number(limit) <= 0)) {
      error.textContent = 'Follow-up limit must be greater than zero.'; error.hidden = false; return;
    }
    const submittedSettings = JSON.stringify([...data]);
    const payload = {
      analysis: 'kaplan_meier', dataset: 'breast_clinical',
      filters: ['histology', 'stage', 'grade'].flatMap(variable => {
        const values = data.getAll(variable).map(Number);
        return values.length ? [{ variable, values }] : [];
      }),
      settings: { survival: data.get('survival'), follow_up_limit: limit === '' ? null : Number(limit),
        grouping: { type: 'clinical', variable: data.get('grouping') } }
    };
    button.disabled = true; error.hidden = true;
    status.textContent = 'Running analysis. This may take a moment…'; status.hidden = false;
    document.querySelector('.results-card').setAttribute('aria-busy', 'true');
    try {
      const response = await readResponse(await fetch('/api/v1/analyses', {
        method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(payload)
      }));
      const result = await response.json();
      const resultUrl = new URL(result.links.display, window.location.origin);
      if (resultUrl.origin !== window.location.origin) throw new Error('Unexpected result location.');
      const fragmentUrl = new URL(resultUrl); fragmentUrl.searchParams.set('fragment', '1');
      const fragment = await readResponse(await fetch(fragmentUrl));
      content.innerHTML = await fragment.text();
      content.dataset.hasResults = 'true'; completedSettings = submittedSettings;
      stale.hidden = submittedSettings === JSON.stringify([...new FormData(form)]);
      history.pushState({}, '', resultUrl.pathname);
    } catch (failure) {
      error.textContent = failure.message || 'Unable to reach the analysis service. Please try again.';
      error.hidden = false;
    } finally {
      button.disabled = false; status.hidden = true;
      document.querySelector('.results-card').removeAttribute('aria-busy');
    }
  });
  window.addEventListener('popstate', () => window.location.reload());
})();
