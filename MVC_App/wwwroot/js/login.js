(function () {
  'use strict';

  var form = document.getElementById('login-form');
  var email = document.getElementById('email');
  var password = document.getElementById('password');
  var toggle = document.getElementById('toggle-password');
  var submit = document.getElementById('submit');
  var formError = document.getElementById('form-error');

  // Show / hide password
  toggle.addEventListener('click', function () {
    var show = password.type === 'password';
    password.type = show ? 'text' : 'password';
    toggle.textContent = show ? 'Hide' : 'Show';
    toggle.setAttribute('aria-label', show ? 'Hide password' : 'Show password');
    toggle.setAttribute('aria-pressed', String(show));
  });

  function setError(input, message) {
    var box = document.getElementById(input.id + '-error');
    box.textContent = message;
    input.setAttribute('aria-invalid', message ? 'true' : 'false');
  }

  function validate() {
    var ok = true;
    var emailPattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

    if (!email.value.trim()) { setError(email, 'Enter your email address.'); ok = false; }
    else if (!emailPattern.test(email.value.trim())) { setError(email, 'Enter an email like you@example.com.'); ok = false; }
    else { setError(email, ''); }

    if (!password.value) { setError(password, 'Enter your password.'); ok = false; }
    else if (password.value.length < 8) { setError(password, 'Passwords have at least 8 characters.'); ok = false; }
    else { setError(password, ''); }

    return ok;
  }

  // Clear an error as soon as the person starts fixing it
  [email, password].forEach(function (input) {
    input.addEventListener('input', function () {
      if (input.getAttribute('aria-invalid') === 'true') { validate(); }
    });
  });

  form.addEventListener('submit', function (event) {
    formError.textContent = '';
    if (!validate()) {
      event.preventDefault();
      (email.getAttribute('aria-invalid') === 'true' ? email : password).focus();
      return;
    }
    // Normal MVC form post continues from here.
    submit.disabled = true;
    submit.textContent = 'Signing in…';
  });

  /* OPTIONAL: sign in through an API instead of a form post.
     Uncomment, and add event.preventDefault() at the top of the submit handler's success path.

  async function loginWithApi() {
    var response = await fetch('/api/auth/login', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ email: email.value.trim(), password: password.value })
    });
    if (!response.ok) { throw new Error('Those details did not match. Check them and try again.'); }
    var data = await response.json();       // e.g. { token: "..." }
    window.location.href = '/Home/Index';
  }
  */
})();
