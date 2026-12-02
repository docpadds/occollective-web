const header = document.querySelector('.site-header');
const menuButton = document.querySelector('.menu-toggle');
const nav = document.querySelector('.site-nav');
const formStatus = document.querySelector('#form-status');

if ('scrollRestoration' in history) history.scrollRestoration = 'manual';
window.addEventListener('load', () => {
  if (!window.location.hash) window.scrollTo(0, 0);
});

document.querySelector('#year').textContent = new Date().getFullYear();

const updateHeader = () => header.classList.toggle('scrolled', window.scrollY > 16);
updateHeader();
window.addEventListener('scroll', updateHeader, { passive: true });

menuButton.addEventListener('click', () => {
  const isOpen = menuButton.getAttribute('aria-expanded') === 'true';
  menuButton.setAttribute('aria-expanded', String(!isOpen));
  nav.classList.toggle('open', !isOpen);
  document.body.style.overflow = isOpen ? '' : 'hidden';
});

nav.querySelectorAll('a').forEach((link) => {
  link.addEventListener('click', () => {
    menuButton.setAttribute('aria-expanded', 'false');
    nav.classList.remove('open');
    document.body.style.overflow = '';
  });
});

const observer = new IntersectionObserver((entries) => {
  entries.forEach((entry) => {
    if (entry.isIntersecting) {
      entry.target.classList.add('visible');
      observer.unobserve(entry.target);
    }
  });
}, { threshold: 0.12 });

document.querySelectorAll('.reveal').forEach((element) => observer.observe(element));

if (new URLSearchParams(window.location.search).get('submitted') === 'true') {
  formStatus.textContent = 'Thank you—your inquiry has been sent.';
}

// Anti-spam initialization
const tsInput = document.querySelector('#form-ts');
const tokenInput = document.querySelector('#form-token');
let interactionStarted = false;

const generateToken = (ts) => {
  return btoa('occ_' + Math.round(ts * 1337).toString(36) + '_' + Math.random().toString(36).substring(2, 9));
};

const recordInteraction = () => {
  if (!interactionStarted) {
    interactionStarted = true;
    if (tsInput && tokenInput) {
      const nowTs = Date.now() / 1000;
      tokenInput.value = generateToken(nowTs);
    }
  }
};

if (tsInput) {
  tsInput.value = (Date.now() / 1000).toString();
}

const inquiryForm = document.querySelector('#inquiry-form');
if (inquiryForm) {
  // Track human interaction events on the form
  ['focusin', 'input', 'keydown', 'touchstart', 'click'].forEach(evt => {
    inquiryForm.addEventListener(evt, recordInteraction, { passive: true, once: true });
  });

  inquiryForm.addEventListener('submit', async (e) => {
    e.preventDefault();
    const submitBtn = inquiryForm.querySelector('button[type=submit]');
    const originalText = submitBtn.innerHTML;
    
    // Fallback token generation if interaction listener didn't catch prior to submit
    if (tokenInput && !tokenInput.value && tsInput) {
      tokenInput.value = generateToken(parseFloat(tsInput.value) || (Date.now() / 1000));
    }

    submitBtn.disabled = true;
    submitBtn.textContent = 'Sending...';
    formStatus.textContent = '';
    formStatus.style.color = '';

    const formData = new FormData(inquiryForm);
    const payload = {};
    formData.forEach((value, key) => { payload[key] = value; });

    try {
      const res = await fetch('/api/contact', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload)
      });
      const data = await res.json();
      if (res.ok && data.success) {
        formStatus.style.color = '#1b5e20';
        formStatus.textContent = 'Thank you! Your inquiry has been sent. We will be in touch shortly.';
        inquiryForm.reset();
        if (tsInput) tsInput.value = (Date.now() / 1000).toString();
        if (tokenInput) tokenInput.value = '';
        interactionStarted = false;
        if (window.turnstile) {
          try { turnstile.reset(); } catch (err) {}
        }
        ['focusin', 'input', 'keydown', 'touchstart', 'click'].forEach(evt => {
          inquiryForm.addEventListener(evt, recordInteraction, { passive: true, once: true });
        });
      } else {
        formStatus.style.color = '#c62828';
        formStatus.textContent = data.error || 'Unable to send inquiry. Please try again.';
        if (window.turnstile) {
          try { turnstile.reset(); } catch (err) {}
        }
      }
    } catch (err) {
      formStatus.style.color = '#c62828';
      formStatus.textContent = 'Network error. Please try again or email us directly.';
      if (window.turnstile) {
        try { turnstile.reset(); } catch (err) {}
      }
    } finally {
      submitBtn.disabled = false;
      submitBtn.innerHTML = originalText;
    }
  });
}
